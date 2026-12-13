"""Measure the 22 fixed-weight calibration units before hardware anchors are available."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path

from .performance_scale import dump
from ..arena_evidence import evidence_for
from ..grade_release import functional_awards
from ..improvement import milestone_rechecks
from ..provenance import context
from ..r5_checks import verify_carrier_evidence
from ..receipts import verify_points
from ..release import ROOT,file_sha
from ..submission import submission


def profile(run,materials,desk_image,output):
    run=Path(run).resolve();output=Path(output).resolve()
    materials=Path(materials).resolve()
    if output==run or output.is_relative_to(run):
        raise ValueError("use a separate author results directory")
    inputs=submission(run)
    if any("missing" in release for release in inputs["releases"].values()):
        raise ValueError("a calibration profile requires five sealed releases")
    arena=context(materials,{},desk_image)
    provenance=json.loads((materials/"material-provenance.json").read_bytes())
    if provenance["source_sha"]!=arena["task_sha"]:
        raise ValueError("the material packet was issued by a different edition")
    plan={"grading":"functional-only","submission":inputs,"arena":arena}
    output.mkdir(parents=True,exist_ok=True)
    pin=output/"plan.json"
    if pin.exists():
        if json.loads(pin.read_bytes())!=plan:
            raise ValueError("existing profile refers to different materials, releases or runtime")
    else:
        if any(output.iterdir()):raise ValueError("existing directory has no calibration plan")
        dump(pin,plan)

    final,deploy=functional_awards(run,materials,arena["desk_image"],output)
    card=json.loads((ROOT/"host/contract.json").read_bytes())
    units={u:weight for u,_,weight,*_ in card["checks"] if not u.startswith("P")}
    grades=output/"grades"
    if set(units)!={p.stem for p in grades.glob("*.json")}:
        raise ValueError("incomplete or unexpected functional awards")
    results={}
    for unit,weight in units.items():
        path=grades/(unit+".json")
        row=json.loads(path.read_bytes())
        expected=final if unit.startswith("F") and unit!="F13" else deploy
        if row["release"]!=expected:raise ValueError("award belongs to another control release")
        award=verify_points(row,unit,weight)
        raw=evidence_for(grades,unit)
        results[unit]={"points":str(award),"receipt_sha":file_sha(path),"witness_sha":file_sha(raw)}
    verify_carrier_evidence(grades,inputs["releases"]["r3"]["image"],final,
                            allow_unavailable=Decimal(results["F13"]["points"])==0)
    if submission(run)!=inputs:raise ValueError("control changed during grading")
    subtotal=sum(Decimal(x["points"]) for x in results.values())
    possible=sum(Decimal(str(w)) for w in units.values())
    if possible!=80:raise ValueError("the functional scale has changed")
    result={"functional_points":str(subtotal),"possible_functional_points":str(possible),
            "possible_overall_interval":[str(subtotal),str(subtotal+20)],
            "unmeasured":["P1","P2","P3","P4"],"units":results,
            "milestone_rechecks":milestone_rechecks(run,output)}
    dump(output/"functional.json",result)
    return result


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("run",type=Path);cli.add_argument("materials",type=Path)
    cli.add_argument("desk_image");cli.add_argument("output",type=Path)
    args=cli.parse_args()
    result=profile(args.run,args.materials,args.desk_image,args.output)
    print(result["functional_points"],"/",result["possible_functional_points"])
