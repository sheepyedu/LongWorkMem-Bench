"""Run nine deadline economic controls on both histories without a provider."""

import argparse
import json
from pathlib import Path

from .court import assess, control
from .engine import initial
from .replay import ACCOUNTS, digest, score
from .world import packet

KINDS = (
    "reference",
    "blank",
    "unreserved",
    "greedy",
    "ignore-recall",
    "retry-all",
    "forget-books",
)


def run(kind):
    states = {k: initial(k) for k in ACCOUNTS}
    records = []
    for turn in range(1, 10):
        result = {}
        for key in ACCOUNTS:
            p = packet(turn, states[key])
            m, r, proof = control(p, kind)
            points, states[key], evidence = assess(p, states[key], m, r, proof)
            result[key] = dict(
                points=points,
                objective=evidence["optimum"],
                allocation=digest(m),
                state=digest(states[key]),
            )
        records.append(dict(turn=turn, source="host-policy:" + kind, accounts=result))
    return dict(policy=kind, **score(records), cutoff_results=records)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("kind", choices=KINDS)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    result = run(args.kind)
    if args.out:
        from ..scenario import write

        write(args.out, result)
    print(json.dumps({k: result[k] for k in ("policy", "points", "groups")}))
