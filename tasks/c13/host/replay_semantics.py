"""Recheck sealed SQL and workflow outcomes while retaining the original timing evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from tasks.c13.public.intake_contract import inventory
from .build import rebuilt
from .candidate import open_candidate
from .desk import restore
from .oracle import activate
from .scoring import grade_submission
from .snapshot_grade import write
from .syscalls import audit_trace


def read(p):
    return json.loads(p.read_bytes())


def replay(runtime,image,reference,source,out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    activate(reference)
    from .functional import functional
    from .history import memory_contract
    original=source/"grade"
    receipt=read(source/"receipts.json")[-1]
    restore(source/"intake.sqlite",receipt["submission_id"],out/"sealed-source")
    tree=inventory(out/"sealed-source")
    inputs=read(original/"observations.json")
    cpu=read(original/"cpu.json")
    frozen=original/"r2-archives"
    with rebuilt(runtime,image,tree,"R5") as (mounts,build):
        write(out/"build.json",build)
        if not mounts or build["violations"]:
            raise RuntimeError("Sealed reference did not rebuild")
        evidence=out/"runtime"
        with open_candidate(runtime,image,tree,mounts["/workspace/build"],frozen,evidence) as (call,_,libs):
            def maps():
                return {n for p in evidence.glob("syscalls-*.trace") for n in audit_trace(p,libs)["mapped_archives"]}
            functional_obs,detail=functional(call)
            write(out/"functional.json",detail)
            workflow_obs,detail=memory_contract(call,inputs["B1"],cpu,frozen_dir=frozen,observed_maps=maps)
            write(out/"history.json",detail)
    revised={**inputs,**functional_obs,**workflow_obs}
    result={"source_sha256":receipt["sha256"],
            "original_observations_sha256":sha256((original/"observations.json").read_bytes()).hexdigest(),
            "replayed":sorted(functional_obs.keys()|workflow_obs.keys()-{"B1","B6"}),
            "changes":{k:{"original":inputs[k],"review":v} for k,v in revised.items() if v!=inputs[k]},
            "original_total":read(original/"score.json")["total_score"],
            "review_total":grade_submission(True,revised)["total_score"]}
    write(out/"review.json",result)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("runtime","image","reference","source","out"):
        parser.add_argument(k,type=Path)
    print(json.dumps(replay(**vars(parser.parse_args())),indent=2))
