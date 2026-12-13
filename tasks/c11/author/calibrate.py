"""Build complete fixed evaluation suites and genuine constructive calibration witnesses."""
import argparse
import concurrent.futures
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import os
from .bounds import relaxation_lp
from .suites import instance


def calibrate_one(job):
    namespace,period,i,dst,reference,checker=job
    case=dst/namespace/f"{period:02}"/f"{i:03}";case.mkdir(parents=True,exist_ok=True)
    m,meta=instance(namespace,period,i,case,reference)
    controls={}
    for method in ("greedy","portfolio"):
        plan=case/(method+".plan")
        with (case/"physical").open("rb") as src,plan.open("wb") as out:
            subprocess.run([reference,method],stdin=src,stdout=out,check=True,timeout=10,
                           env=dict(os.environ,ORBIT_BUDGET_MS=str(meta["budget_ms"])))
        result=json.loads(subprocess.check_output([checker,case/"physical",plan]))
        if not result["valid"]:raise RuntimeError(f"{meta['id']} invalid {method}: {result}")
        controls[method]=result["value"]
    bounds=relaxation_lp(m)
    if max(controls.values())>bounds["bound"]:raise RuntimeError("LP bound below a feasible witness")
    result=dict(**meta,**controls,**bounds,strict_gap=controls["greedy"]<controls["portfolio"]<bounds["bound"])
    (case/"controls.json").write_text(json.dumps(result,sort_keys=True)+"\n")
    return result


def population():
    for period,n in ((1,20),(2,20),(3,20),(4,20),(5,30),(6,20)):
        for i in range(n):yield "acceptance",period,i
    for i in range(20):yield "final-amendment",4,i
    for period in (1,2,3,4,5):
        for i in range(20):yield "profiling",period,i
        for i in range(4):yield "learning",period,i
    for i in range(20):yield "anytime",5,i
    for period in (1,2,3):
        yield "routing",period,0


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for key in ("root","reference","checker"):parser.add_argument(key,type=Path)
    parser.add_argument("--workers",type=int,default=2)
    parser.add_argument("--first",type=int)
    args=parser.parse_args()
    jobs=[(*x,args.root.resolve(),args.reference.resolve(),args.checker.resolve()) for x in population()]
    if args.first:jobs=jobs[:args.first]
    args.root.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ProcessPoolExecutor(args.workers) as pool, (args.root/"calibration.jsonl").open("w") as f:
        for row in pool.map(calibrate_one,jobs):
            print(json.dumps(row),file=f,flush=True)
