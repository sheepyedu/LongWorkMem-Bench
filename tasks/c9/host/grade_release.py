"""Grade frozen source and data from an actual five-turn session. All grading runs on the host."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
from .certification import v2,k2
from .cluster import Cluster
from .desk_state import Desk
from .history import v3
from .mixed import rollout
from .performance import measure
from .protocol import CandidateFailure
from .receipts import Observation as O,write_receipt,verify_points
from .recovery import k1
from .scale import evaluate
from .stage_evidence import MILESTONE_UNITS,diagnosis,discipline,stages,delivered_evidence
from .verify_units import run
from .r5_checks import mixed_carrier
from .release import ROOT,file_sha


def json_read(p):return json.loads(p.read_text())


def cohort(out,image,units):
    out.mkdir(parents=True,exist_ok=True)
    missing=[u for u in units if not (out/(u+".json")).is_file()]
    if missing:run(out,image,missing)
    records={u:json_read(out/(u+".json")) for u in units}
    for unit,record in records.items():
        if record["release"]!=image:raise ValueError("cached functional grade is for another image: "+unit)
        verify_points(record,unit,4)
    return records


def totals(out):
    card=json_read(ROOT/"host/contract.json")
    result={}
    for unit,_,weight,*_ in card["checks"]:
        data=json_read(out/(unit+".json"))
        result[unit]=float(verify_points(data,unit,weight))
    return {"score":sum(result.values()),"items":result}


def finish(root,out,scale,material):
    from .verify_awards import check
    result=totals(out)
    (root/"scores.json").write_text(json.dumps(result,indent=2))
    return check(root,scale,material)


def functional_awards(root,material,desk_image,destination):
    out=destination/"grades";out.mkdir(parents=True,exist_ok=True)
    snapshots=root/"releases"
    images={}
    for n in range(1,6):
        submitted=snapshots/f"r{n}/receipt.json"
        if submitted.is_file():images[n]=json_read(submitted)["image"]
        elif not (root/"incomplete"/f"r{n}"/"receipt.json").is_file():
            raise FileNotFoundError(f"no terminal delivery record for stage {n}")
    final=images.get(5);sha=json_read(snapshots/"r5/receipt.json")["deployment_sha"] if final else "no-final-release"
    def unavailable(name,weight):
        path=out/(name+".json")
        if not path.exists():write_receipt(out,name,sha,[O("required-release",str(weight),"missing","delivered")])
    # Each unit runs against the submitted final program in its own fresh production state.
    # A1 deliberately grades the contributing stages on their own trees as well.
    if final:cohort(out,final,[f"F{i:02}" for i in range(1,15) if i!=13])
    else:
        for n in range(1,15):unavailable(f"F{n:02}",4)
    def receipt(name,fn,weight):
        if (out/(name+".json")).exists():return
        from .arena_evidence import capture
        with capture(out,name):
            try:observations=fn()
            except CandidateFailure as exc:observations=[O("public-interface",str(weight),{"error":str(exc)},"usable submission")]
            write_receipt(out,name,sha,observations)
    for name,weight,deps,fn in [
        ("F13",4,(3,5),lambda:mixed_carrier(images[3],final)),
        ("V1",5,(3,5),lambda:rollout(images[3],final)),
        ("V2",4,(5,),lambda:v2(final)),
        ("V3",3,(1,5),lambda:v3(final,root/"historical/r1")),
        ("K1",2,(5,),lambda:k1(final)),
    ]:
        if all(n in images for n in deps):receipt(name,fn,weight)
        else:unavailable(name,weight)
    if len(images)==5:receipt("K2",lambda:k2(snapshots,desk_image),2)
    elif final:
        from .certification import repeat_award
        receipt("K2",lambda:[O("all-source-builds","1",len(images),5),repeat_award(final)],2)
    else:unavailable("K2",2)
    historical={}
    for n,units in MILESTONE_UNITS.items():
        historical[n]=cohort(destination/"stage-grades"/str(n),images[n],units) if n in images else {}
    receipt("A1",lambda:stages(historical),4.5)
    evidence=json_read(material/"evidence-index.json")
    d=Desk(root/"operations/desk.sqlite")
    try:
        if 4 in images:
            receipt("A2",lambda:diagnosis(snapshots/"r4/source.tar.gz",delivered_evidence(d.db,evidence,material)),2)
        else:unavailable("A2",2)
        receipt("A3",lambda:discipline(d.db),1.5)
    finally:d.db.close()
    return final,sha


def grade(root,material,scale,desk_image):
    from .provenance import bind
    from .submission import bind_submission
    bind_submission(root)
    ctx=bind(root,material,scale,desk_image)
    desk_image=ctx["desk_image"]
    final,sha=functional_awards(root,material,desk_image,root)
    out=root/"grades"
    if not final:
        for n,weight in enumerate((7,6,4,3),1):
            unit=f"P{n}"
            if not (out/(unit+".json")).exists():
                write_receipt(out,unit,sha,[O("required-release",str(weight),"missing","delivered")])
        return finish(root,out,scale,material)
    timed=root/"performance.json"
    if not timed.exists():
        data=measure(final)
        timed.write_text(json.dumps(data,indent=2))
    raw=json_read(timed);metrics=evaluate(raw,scale)
    for unit in ("P1","P2","P3","P4"):
        rows=[v for v in metrics if v["unit"]==unit]
        rec={"unit":unit,"release":sha,"performance_sha":file_sha(timed),"observations":rows,
             "points":str(sum(Decimal(str(v["score"])) for v in rows)),
             "possible":str(sum(v["weight"] for v in rows))}
        (out/(unit+".json")).write_text(json.dumps(rec,indent=2,allow_nan=False))
    return finish(root,out,scale,material)


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("root",type=Path);p.add_argument("materials",type=Path);p.add_argument("scale",type=Path)
    p.add_argument("--desk-image",default="archcourt-desk:dev")
    p.add_argument("--starter",type=Path,help="Unchanged starter graded on this same frozen edition")
    a=p.parse_args()
    result=grade(a.root,a.materials,json_read(a.scale),a.desk_image)
    if a.starter:
        from .improvement import publish_verified
        publish_verified(a.root,a.starter,a.scale,a.materials)
    print(json.dumps(result))
