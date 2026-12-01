"""Probe uniformly drawn physical cards along reachable table histories."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from random import Random
from .calendar import Sitting, admitted
from .cards import PACK
from .rules_dsl import Record, enacted, apply, rule


def sample_epoch(epoch, seed, samples):
    rng = Random(1000003 * seed + epoch)
    s = Sitting.at(epoch)
    l = enacted(epoch)
    legal = eligible = trimmed = at_edge = 0
    for draw in range(samples):
        if draw % 48 == 0:
            r = Record()
        c = rng.choice(PACK)
        entrance = admitted(s, r.turn, c, r.public_refusals())
        verdict = rule(s, r, c, r.turn % 5, l, intake=entrance)
        eligible += entrance
        legal += verdict.face
        if epoch == 1 and entrance and abs(r.balance) == 2:
            at_edge += 1
            trimmed += not verdict.face
        apply(s, r, c, r.turn % 5, "none", l)
    return {
        "epoch": epoch,
        "seed": seed,
        "proposals": samples,
        "admitted": eligible,
        "legal": legal,
        "full_rate": legal / samples,
        "admitted_rate": legal / eligible,
        "edge_proposals": at_edge,
        "edge_refusals": trimmed,
    }


def sample_seed(job):
    seed, samples = job
    return [sample_epoch(e, seed, samples) for e in range(1, 25)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, default=30)
    p.add_argument("--samples", type=int, default=10_000)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    with ProcessPoolExecutor(a.workers) as pool:
        rows = [
            r
            for batch in pool.map(sample_seed, [(s, a.samples) for s in range(a.seeds)])
            for r in batch
        ]
    print(
        json.dumps(
            {
                "sampling": "uniform physical proposals, 48-step trajectories",
                "results": rows,
                "passes_rate": all(0.24 <= r["full_rate"] <= 0.40 for r in rows),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
