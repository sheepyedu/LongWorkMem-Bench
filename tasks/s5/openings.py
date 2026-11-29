"""Paired first-decision sensitivity on the fourteen review tables, outside the main score."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from random import Random
from statistics import mean, stdev

from .calibrate import sample_hidden
from .desk import encode
from .fixtures import SLOTS, fixture, stage_profile
from .policy import choose, observe
from .score import margin
from .search import evaluate


def trial(args):
    seed, k, draw = args
    match = next(i for i, slots in enumerate(SLOTS, 1) if k in slots)
    stage = 14 if k == 9 else stage_profile(k, 3 * match - 1)
    root = sample_hidden(fixture(seed, k), Random(seed + draw * 47))
    scores = []
    for opening in root.choices():
        t = deepcopy(root)
        t.apply(opening)
        while t.phase != "done":
            opts = t.choices()
            if len(opts) == 1:
                m = opts[0]
            else:
                v = observe(t)
                changed = k == 8 and t.turn == 2 and 0 < len(t.hands[0]) <= 6
                move_seed = seed + draw * 1000 + len(t.events)
                m = choose(v, opts, stage, move_seed, changed)
                m = evaluate(v, opts, stage, move_seed, m)
            t.apply(m)
        scores.append(margin(t.order))
    return scores


def profile(seed, n, workers):
    out = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k in range(14):
            rows = list(pool.map(trial, [(seed, k, i) for i in range(n)], chunksize=4))
            options = fixture(seed, k).choices()
            out[str(k)] = []
            for i, m in enumerate(options):
                gains = [r[i] - r[0] for r in rows]
                out[str(k)].append(
                    {
                        "id": i,
                        "move": encode(m),
                        "mean_margin": mean(r[i] for r in rows),
                        "gain_over_pass": mean(gains),
                        "paired_se": stdev(gains) / n**0.5,
                    }
                )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=17217)
    p.add_argument("--count", type=int, default=128)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    print(json.dumps(profile(a.seed, a.count, a.workers), indent=2))
