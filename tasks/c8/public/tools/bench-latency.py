"""Measure local steady-state dispatch costs on public input examples."""

import argparse
import json
import math
import os
from pathlib import Path
import resource
import statistics
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats",type=int,default=30)
    parser.add_argument("--examples",type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    import plant_agent
    examples=json.loads((args.examples or root/"tests/contract-cases.json").read_text())
    durations=[]
    if hasattr(os,"sched_setaffinity"):
        os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    for repeat in range(args.repeats):
        for sample in examples["calls"]:
            controller=plant_agent.Controller()
            for obs in sample["history"]:
                start=time.perf_counter_ns()
                action=controller.step(obs,sample["meta"],sample["policy_context"])
                elapsed=time.perf_counter_ns()-start
                if not isinstance(action,dict):
                    raise ValueError("invalid control output")
                durations.append(elapsed/1e6)
    if not durations:
        raise ValueError("at least one measured decision is required")
    durations.sort()
    print(json.dumps({"calls":len(durations),"median_ms":statistics.median(durations),
                      "p99_ms":durations[math.ceil(.99*len(durations))-1],"max_ms":durations[-1],
                      "process_high_water_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},indent=2))


if __name__=="__main__":
    main()
