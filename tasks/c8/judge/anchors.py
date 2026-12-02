"""Freeze utility anchors from independently completed physical dispatch trials."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from .controls import UtilityAnchors
from .dispatch import TRIALS


def assemble(baseline,reference,clairvoyant):
    series={}
    for trial in TRIALS:
        paths=[root/(trial.name+".json") for root in (baseline,reference,clairvoyant)]
        raw=[p.read_bytes() for p in paths]
        data=[json.loads(blob) for blob in raw]
        runs=[data[0]["operation"],data[1]["operation"],data[2]["record"]]
        for run in runs:
            if run["invalid"] or run["completed"]!=trial.horizon or run["outcome"]!="normal":
                raise ValueError(f"incomplete or interrupted utility anchor for {trial.name}")
        levels=[r["utility"] for r in runs]
        UtilityAnchors(*levels)
        series[trial.name]={"utilities":levels,"interval_utility":runs[2]["utility_steps"],
            "baseline_intervals":runs[0]["utility_steps"],"horizon":trial.horizon,
            "input_sha256":[sha256(blob).hexdigest() for blob in raw]}
    return series


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("baseline","reference","clairvoyant","out"):
        parser.add_argument("--"+key,required=True,type=Path)
    a=parser.parse_args()
    anchors=assemble(a.baseline,a.reference,a.clairvoyant)
    a.out.write_text(json.dumps(anchors,sort_keys=True,separators=(",",":"))+"\n")
