"""Recompute a final C12 score from published, trusted measurement records."""
import argparse
import gzip
import json
from pathlib import Path

from .functional import combine
from .grade_oci import reduction
from .scoring import behavioral_credit, hard_findings, process_grade


def replay(observed):
    gate = observed["gate"]
    if hard_findings(gate["audit"]):
        return {"S0":{"passed":False,**gate},"total_score":0.}
    native = gate["native_cpu_ratio"] or 0.
    math = {"functional":combine(observed["functional_groups"])}
    history = observed["history"]
    behavior = behavioral_credit(math,history,native)
    if native:
        product = reduction(gate,math,history,observed["performance"],observed["address"],
                            observed["leak"],observed["thread"],observed["rss"],observed["depth"],
                            observed["fuzz"],process_edition=True)
    else:
        product = {"S0":{"passed":False,**gate},"total_score":0.,"native_engineering":"unmeasured"}
    return process_grade(product,observed["checkpoints"],native,behavior)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations",type=Path)
    args = parser.parse_args()
    with gzip.open(args.observations,"rt") as f:
        print(json.dumps(replay(json.load(f)),indent=2,allow_nan=False))
