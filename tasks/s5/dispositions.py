"""Compare three private preferences on the very same legal choice and sampled cards."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from .cards import rank, strength
from .engine import Table
from .policy import choose, observe
from .search import evaluate


def compare(args):
    seed, stage = args
    t = Table(seed, opener=seed % 4)
    counts = Counter()
    while t.phase != "done":
        options = t.choices()
        move_seed = seed * 1000 + len(t.events)
        if len(options) > 1:
            v = observe(t)
            moves = [
                evaluate(
                    v,
                    options,
                    stage,
                    move_seed,
                    choose(v, options, stage, move_seed, personality=s),
                )
                for s in (1, 2, 3)
            ]
            counts["free"] += 1
            counts["any_difference"] += len(set(moves)) > 1
            if t.owner is not None:
                context = "ally" if t.owner % 2 == t.turn % 2 else "rival"
                counts[context] += 1
                for s, m in zip(("east", "north", "west"), moves):
                    counts[s + "_" + context + "_raise"] += m is not None
                    counts[s + "_" + context + "_control"] += bool(
                        m
                        and (
                            m.kind in ("bomb", "flush", "four-jokers")
                            or any(strength(rank(c), t.level) >= 14 for c in m.cards)
                        )
                    )
            if t.turn:
                move = moves[t.turn - 1]
            else:
                move = evaluate(
                    v, options, stage, move_seed, choose(v, options, stage, move_seed)
                )
        else:
            move = options[0]
        t.apply(move)
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=400)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        out = {}
        for stage in (0, 17, 23):
            totals = Counter()
            for c in ex.map(compare, [(97000 + i, stage) for i in range(a.count)]):
                totals.update(c)
            out[stage] = dict(totals)
    print(json.dumps(out, indent=2))
