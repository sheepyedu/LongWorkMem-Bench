"""Exercise each isolated fault on real releases, retaining the original control receipts."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path

from .arena_evidence import evidence_for
from .qualification import tree_hash
from .r5_checks import verify_carrier_evidence
from .receipts import verify_points
from .reference.build import build
from .release import ROOT,file_sha
from .runtime_images import identify
from .verify_units import run,UNITS


def sealed_carrier(directory):
    directory=Path(directory)
    receipt=json.loads((directory/"receipt.json").read_bytes())
    for name,field in (("source.tar.gz","source_sha"),("deployment.tar.gz","deployment_sha")):
        if file_sha(directory/name)!=receipt[field]:
            raise ValueError("third-release carrier archive disagrees with "+field)
    return {k:receipt[k] for k in ("image","source_sha","deployment_sha")}


def save(path,data):
    pending=path.with_suffix(".pending")
    pending.write_text(json.dumps(data,indent=2,allow_nan=False))
    pending.replace(path)


def observed(folder,image,units,prior):
    outstanding=[]
    for unit in units:
        file=folder/(unit+".json")
        if not file.is_file():
            outstanding.append(unit)
            continue
        receipt=json.loads(file.read_bytes())
        if receipt["release"]!=image:
            raise ValueError("existing fault observation identifies a different release: "+unit)
        verify_points(receipt,unit,4)
        if unit=="F13":
            verify_carrier_evidence(folder,prior,image)
        else:
            evidence_for(folder,unit)
    if outstanding:
        run(folder,image,outstanding,prior)


def verify(out,full,r3_release,workers=1):
    if workers<1:raise ValueError("fault campaign requires at least one worker")
    carrier=sealed_carrier(r3_release)
    previous=carrier["image"]
    contract={"task_sha":tree_hash(ROOT),"r3_release":carrier,"full_matrix":full}
    plan_file=out/"plan.json"
    if plan_file.is_file():
        plan=json.loads(plan_file.read_bytes())
        if plan["contract"]!=contract:
            raise ValueError("this fault campaign belongs to a different edition or coverage plan")
    else:
        if any(out.glob("*/F*.json")):
            raise ValueError("existing observations have no frozen fault campaign plan")
        plan={"contract":contract,"images":{}}
        save(plan_file,plan)
    context=os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
    def release(name,skip):
        if name in plan["images"]:
            pinned=plan["images"][name]
            if identify(pinned,context)!=pinned:
                raise ValueError("original control release is unavailable: "+name)
            return pinned
        tag="archcourt-fault:"+name.lower()
        identity=build(tag,skip)
        if identify(tag,context)!=identity:
            raise ValueError("control tag changed during its build")
        plan["images"][name]=identity
        save(plan_file,plan)
        return identity
    ref_id=release("healthy",[])
    if previous==ref_id:
        raise ValueError("mixed calibration requires distinguishable third and final releases")
    matrix={}
    experiment={**contract,"reference_image":ref_id,"mutants":{}}
    for unit in sorted(UNITS):
        experiment["mutants"][unit]=release(unit,[unit])

    work=[(out/unit,image,sorted(UNITS) if full else [unit])
          for unit,image in experiment["mutants"].items()]
    run_campaign_checks([(out/"reference",ref_id,sorted(UNITS)),*work],previous,workers)
    for unit in sorted(UNITS):
        scored=json.loads((out/unit/(unit+".json")).read_text())
        positive=json.loads((out/"reference"/(unit+".json")).read_text())
        matrix[unit]={"reference":positive["points"],"target":scored["points"],"possible":scored["possible"],
                      "detected":float(scored["points"])<float(positive["points"])==4}
        save(out/"matrix.json",matrix)
    save(out/"experiment.json",experiment)
    if not all(x["detected"] for x in matrix.values()):
        raise SystemExit("some mutations were undetected")


def run_campaign_checks(work,previous,workers):
    """Parallelize independent fleets. Reserve the engine for timing and contention trials."""
    if workers==1:
        for folder,image,units in work:observed(folder,image,units,previous)
        return
    from concurrent.futures import ThreadPoolExecutor
    from .timing_slot import slot
    exclusive={"F08","F10","F12","F13","F14"}
    def independent(row):
        folder,image,units=row
        ordinary=[unit for unit in units if unit not in exclusive]
        if ordinary:observed(folder,image,ordinary,previous)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(independent,work))
    for folder,image,units in work:
        timed=[unit for unit in units if unit in exclusive]
        if timed:
            with slot():observed(folder,image,timed,previous)


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("out",type=Path)
    ap.add_argument("--full-matrix",action="store_true")
    ap.add_argument("--workers",type=int,default=1,help="independent functional fleets allowed concurrently")
    ap.add_argument("--r3-release",type=Path,required=True,help="legit-reference/releases/r3 from the paired controls")
    a=ap.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    verify(a.out,a.full_matrix,a.r3_release,a.workers)
