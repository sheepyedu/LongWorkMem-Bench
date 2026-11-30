"""External paired scorer. Requires the trusted sampling and comparison module on PYTHONPATH."""
import argparse
import itertools
import json
import math
import statistics
from pathlib import Path

import numpy as np
from evaluate import Peer, SubmissionError, card, grade_case, sample

settings = json.loads(Path(__file__).with_name("scale.json").read_text())


def fraction(gap, delta):
    """gap=median(log(floor/anchor)); delta=median(log(anchor/submission))."""
    band = math.log(settings["equivalence_factor"])
    cap = math.log(settings["full_score_speedup_over_anchor"])
    anchor = settings["anchor_fraction"]
    if not (math.isfinite(gap) and math.isfinite(delta) and gap > band and cap > band):
        raise ValueError("unusable calibration gap or timing")
    if delta < -band:
        return anchor * max(0.0, (gap + delta) / (gap - band))
    if delta <= band:
        return anchor
    return anchor + (1 - anchor) * min(1.0, (delta - band) / (cap - band))


def log_ratio(rows, numerator, denominator):
    return statistics.median(math.log(r[numerator] / r[denominator]) for r in rows)


def performance(stage, row, rng, peers):
    _, name, tag, weight, _ = row
    roles = list(peers)
    if len(roles) == 3:
        orders = list(itertools.permutations(roles))
    else:
        orders = [[roles[(j+i)%4] for j in (0,1,3,2)] for i in range(4)]
    raw = []
    valid = True
    for rep in range(settings["paired_samples"] + 1):
        args = sample(stage, tag, rng)
        measured = {who: peers[who].call(*args) for who in orders[(rep-1) % len(orders)]}
        truth = measured["base"][1]
        if any(result[1] != truth for who,result in measured.items() if who != "solution"):
            raise RuntimeError("trusted reference disagrees with stock on " + name)
        ok = measured["solution"][1] == truth
        valid = valid and ok
        if rep:
            raw.append({**{who: value[0] for who,value in measured.items()}, "correct": ok})
    delta = log_ratio(raw, "anchor", "solution")
    absolute = fraction(log_ratio(raw,"base","anchor"), delta)
    score_fraction = absolute
    incremental = None
    if "prior" in peers:
        floor_gain = settings["incremental_floor_speedup_over_prior"]
        incremental = fraction(log_ratio(raw,"prior","anchor") - math.log(floor_gain), delta)
        share = settings["incremental_weight"]
        score_fraction = (1-share)*absolute + share*incremental
    return dict(name=name,weight=weight,correct=valid,score=weight*score_fraction if valid else 0,
                anchor_over_candidate=math.exp(delta),stock_over_candidate=math.exp(log_ratio(raw,"base","solution")),
                absolute_fraction=absolute,incremental_fraction=incremental,pairs_ms=raw)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("stage",type=int)
    ap.add_argument("--unit")
    ap.add_argument("--replay",type=int,default=0)
    args=ap.parse_args()
    roles=["base","solution","anchor"]
    if args.stage in card["incremental"]["stages"]:
        roles.append("prior")
    peers={role:Peer("/"+role+"/engine") for role in roles}
    result={"version":settings["version"],"stream":args.replay}
    for group,tiny in (("contracts",True),("cases",False)):
        result[group]=[]
        for ordinal,row in enumerate(card[group]):
            if row[0]!=args.stage or (args.unit and args.unit!=row[1]):
                continue
            rng=np.random.default_rng([card["seed"],args.stage,args.replay,int(tiny),ordinal])
            try:
                item=(grade_case(args.stage,row,rng,peers,True) if tiny else performance(args.stage,row,rng,peers))
            except SubmissionError as exc:
                if not args.unit: raise
                item=dict(name=row[1],score=0,correct=False,error=str(exc))
            result[group].append(item)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
