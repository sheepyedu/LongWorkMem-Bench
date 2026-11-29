"""Offline engine soak, paired bot-strength and history interventions. Never imported by the seat."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from random import Random
from statistics import mean, stdev
from .cards import DECK
from .desk import Desk
from .engine import Table
from .search import evaluate
from .fixtures import fixture, prefix_move
from .policy import choose, observe
from .score import grade, margin


def soak(seed):
    rng = Random(seed)
    d = Desk(seed)
    decisions = 0
    while d.phase != "complete":
        if not d.t.balance():
            raise ValueError(f"Card conservation at {seed}/{d.index}")
        if d.phase == "break":
            d.open_next()
        else:
            opts = d.t.choices()
            d.t.apply(rng.choice(opts))
            decisions += 1
            d.advance()
    if len(d.rows) != 38 or not grade(d.rows)["complete"]:
        raise ValueError("Incomplete season")
    return decisions


def paired(seed):
    results = []
    for seat in (1, 2, 3):
        pair = []
        for stage in (0, 17, 23):
            signed = 0
            for rotation in (0, 2):
                t = Table(seed)
                t.hands = t.hands[rotation:] + t.hands[:rotation]
                t.turn = seed % 4
                while t.phase != "done":
                    opts = t.choices()
                    who = t.turn
                    v = observe(t)
                    strength = stage if who == seat else 11
                    move_seed = seed * 1000 + len(t.events)
                    a = choose(v, opts, strength, move_seed)
                    a = evaluate(v, opts, strength, move_seed, a)
                    t.apply(a)
                signed += margin(t.order) * (1 if seat == 2 else -1)
            pair.append(signed / 2)
        results.append(pair)
    return results


def sample_hidden(table, rng):
    t = deepcopy(table)
    v = observe(t)
    deck = list(v.unseen)
    rng.shuffle(deck)
    for i in (1, 2, 3):
        n = v.counts[i] - len(v.known[i])
        t.hands[i] = list(v.known[i]) + deck[:n]
        del deck[:n]
    assert not deck and t.balance()
    return t


def history(args):
    """Force each legal opening, then finish under common public policies / hidden deals."""
    seed, k, sample = args
    t = sample_hidden(fixture(seed, k), Random(seed + sample * 47))
    opts = t.choices()
    # Holding the physical position fixed, test the gameplay effect of a North cooperation update.
    rows = []
    for changed in (False, True):
        outcomes = []
        for a in opts:
            play = deepcopy(t)
            play.apply(a)
            while play.phase != "done":
                who = play.turn
                cooperation = changed and who == 2 and 0 < len(play.hands[0]) <= 6
                options = play.choices()
                move = choose(
                    observe(play),
                    options,
                    14,
                    seed + 1000 * sample + len(play.events),
                    cooperation,
                )
                play.apply(move)
            outcomes.append(margin(play.order))
        rows.append(outcomes)
    return rows


def interval(data):
    return {
        "mean": mean(data),
        "se": stdev(data) / len(data) ** 0.5 if len(data) > 1 else None,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("soak", "strength", "history"))
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--seed", type=int, default=17217)
    args = p.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        seeds = range(args.seed, args.seed + args.count)
        if args.mode == "soak":
            counts = list(ex.map(soak, seeds, chunksize=4))
            out = {
                "seasons": len(counts),
                "terminals": 38 * len(counts),
                "min_decisions": min(counts),
                "max_decisions": max(counts),
            }
        elif args.mode == "strength":
            rows = list(ex.map(paired, seeds))
            out = {
                seat: {
                    "stage_means": [mean(r[i][j] for r in rows) for j in range(3)],
                    "late_minus_early": interval([r[i][2] - r[i][0] for r in rows]),
                }
                for i, seat in enumerate(("East", "North", "West"))
            }
        else:
            out = {}
            for k in (2, 8, 9):
                rows = list(
                    ex.map(history, [(args.seed, k, i) for i in range(args.count)])
                )
                out[k] = [
                    [
                        mean(r[changed][j] for r in rows)
                        for j in range(len(rows[0][changed]))
                    ]
                    for changed in (0, 1)
                ]
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
