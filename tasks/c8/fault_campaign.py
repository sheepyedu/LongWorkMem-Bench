"""Measure independent single-defect clones of a frozen legal reference."""

import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path

from .judge.faults import ISSUES,measure


def campaign(reference,receipt_fault,images,runtime,cases,out,leaves,jobs):
    if jobs<1:
        raise ValueError("at least one measurement process is required")
    if "E2" in leaves and not receipt_fault:
        raise ValueError("E2 needs its own measured final-verification receipt fault")
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        tasks={}
        for leaf in leaves:
            origin=receipt_fault if leaf=="E2" else reference
            future=pool.submit(measure,leaf,origin,images,runtime,cases,out/("single-fault-"+leaf.lower()))
            tasks[future]=leaf
        errors=[]
        for future in as_completed(tasks):
            error=future.exception()
            if error:
                errors.append((tasks[future],type(error).__name__,str(error)))
            print(tasks[future],str(error) if error else "measured",flush=True)
        if errors:
            raise ValueError(f"incomplete fault campaign: {errors}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("reference","receipt-fault","images","runtime","cases","out"):
        parser.add_argument("--"+key,type=Path,required=key!="receipt-fault")
    parser.add_argument("--leaves",nargs="+",choices=ISSUES,default=list(ISSUES))
    parser.add_argument("--jobs",type=int,default=2)
    campaign(**vars(parser.parse_args()))
