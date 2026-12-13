"""Measure the portable first-order comparator on the frozen cases."""

import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import shutil

from .evaluate import case_observe
from .plant import load
from .runtime import Runtime, write_json
from .starter import populate, TASK


def baseline_source(out):
    # The original starter cannot run compressible cases. The CPU comparator
    # adds the executable energy path and retains unoptimized first-order
    # transport and the Jacobi pressure backend on internal flows.
    populate(out,reference=True)
    shutil.copy2(TASK/"starter/linear.cpp",out/"src/linear.cpp")
    p=out/"include/aero.hpp"
    s=p.read_text().replace("second_order{true}, pressure_correction{true}",
                            "second_order{false}, pressure_correction{false}")
    p.write_text(s.replace("multigrid{true}, reorder{true}, sensor{true}",
                           "multigrid{false}, reorder{false}, sensor{false}"))
    for name in ("incompressible","compressible","reconstruction","archive"):
        directory=out/"src"/(name+".cpp")
        directory.write_text("\n".join(row for row in directory.read_text().splitlines()
                                      if not row.lstrip().startswith("#pragma omp"))+"\n")


def measure(bank,out,image,cpus):
    out.mkdir(parents=True,exist_ok=False)
    runtime=Runtime(image,cpus=cpus)
    source=out/"comparison-source"
    baseline_source(source)
    proof,candidate=runtime.build(source,out/"compilation")
    if proof.exit or candidate is None:
        raise ValueError("CPU comparator clean build failed")
    index=load(bank)
    for key,spec in index.items():
        details,_=case_observe(runtime,candidate,bank/"scenes"/key,bank/"baseline"/key,spec)
        print(key,details.status,details.cpu,flush=True)
    write_json(out/"receipt.json",{"cases":list(index),"compiler":proof.details(),
                                   "first_order":True,"parallel_backend":False})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    p.add_argument("--cpus")
    a=p.parse_args()
    measure(a.bank,a.out,a.image,tuple(map(int,a.cpus.split(","))) if a.cpus else None)


if __name__=="__main__":
    main()
