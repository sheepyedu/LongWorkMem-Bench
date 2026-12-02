"""Run the complete evaluator on a clean control and its separately rebuilt counterpart."""
import argparse
import json
from pathlib import Path
from .judging import Evaluator


def exercise(kind,reference,second,starter,cohorts,checker,out):
    candidate=[reference/kind/f"r{s}" for s in range(1,6)]
    independent=[second/kind/f"r{s}" for s in range(1,6)]
    baseline=starter/"releases/r1"
    history=[[candidate[s]] for s in range(5)]
    e=Evaluator(cohorts,checker,out)
    return e.grade(candidate,independent,history,baseline,[])


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("kind",choices=["greedy","portfolio"])
    for n in ("reference","second","starter","cohorts","checker","out"):p.add_argument(n,type=Path)
    a=p.parse_args();print(json.dumps(exercise(a.kind,*(v.resolve() for k,v in vars(a).items() if k!="kind")),indent=2))
