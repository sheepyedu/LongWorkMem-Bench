"""Run the complete host qualification before admitting a native model."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

from .acceptance import check
from .calibrate import CONTROLS
from .edition import WEIGHTS


def run(output, module, *args):
    env=os.environ | {"OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","NUMBA_NUM_THREADS":"1",
                      "PYTHONDONTWRITEBYTECODE":"1"}
    with output.open("w") as log:
        subprocess.run([sys.executable,"-B","-m","tasks.c8."+module,*map(str,args)],
                       env=env,stdout=log,stderr=subprocess.STDOUT,check=True)


def qualify(root, images, runtime, releases, cases, jobs):
    if jobs<1:
        raise ValueError("expected at least one independent seat")
    root.mkdir(parents=True,exist_ok=False)
    ladder=root/"ladder"
    ladder.mkdir()
    logs=root/"logs"
    logs.mkdir()
    solver=["--images",images,"--runtime",runtime]
    dispatch=[*solver,"--releases",releases]
    judging=[*solver,"--cases",cases]
    run(root/"material.json","materials",releases,"--audit-only")
    run(root/"isolation.json","isolation_check",*solver,"--state",root/"namespace-test")
    run(logs/"contracts.log","contract_check","--out",root/"contracts",*solver,"--releases",releases)
    oracle=root/"day-ahead"
    run(logs/"day-ahead.log","judge.clairvoyant","--out",oracle,"--jobs",jobs)
    def control(name):
        desk=root/("desk-"+name)
        schedule=["--schedule",oracle] if name=="oracle-hindsight" else []
        run(logs/(name+"-desk.log"),"calibrate",name,"--root",desk,*dispatch,*schedule)
        module,args=("judge.hindsight_grade",[]) if schedule else ("grade",["measure"])
        run(logs/(name+"-measure.log"),module,*args,"--root",desk,*judging,"--out",ladder/name)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(control,CONTROLS))
    anchors=ladder/"anchors.json"
    run(logs/"anchors.log","judge.anchors","--baseline",ladder/"starter-baseline","--reference",
        ladder/"legit-reference","--clairvoyant",oracle,"--out",anchors)
    reference=root/"desk-legit-reference"
    faulty_receipts=root/"desk-probe-unit-fault"
    run(logs/"probe-unit-fault.log","receipt_fault","--source",reference,"--root",faulty_receipts,*dispatch)
    run(logs/"single-faults.log","fault_campaign","--reference",reference,"--receipt-fault",faulty_receipts,
        *judging,"--out",ladder,"--jobs",jobs)
    for name in (*CONTROLS,*("single-fault-"+leaf.lower() for leaf in WEIGHTS)):
        run(logs/(name+"-settlement.log"),"grade","settle","--out",ladder/name,"--anchors",anchors)
    report=check(ladder,root/"material.json",cases,root/"isolation.json")
    (root/"admission.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return report["passed"]


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("root","images","runtime","releases","cases"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--jobs",type=int,default=2)
    raise SystemExit(0 if qualify(**vars(parser.parse_args())) else 1)
