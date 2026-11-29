"""Public-event style diagnostic. Predict passes, ordinary raises and bomb raises on new deals."""

import argparse
import json
import math
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

from .engine import Table
from .policy import choose, observe
from .search import evaluate


def observations(args):
    seed, stage = args
    t = Table(seed, opener=seed % 4)
    stream = []
    while t.phase != "done":
        who = t.turn
        opts = t.choices()
        if len(opts) == 1:
            move = opts[0]
        else:
            view = observe(t)
            move_seed = seed * 673 + len(t.events)
            move = evaluate(
                view, opts, stage, move_seed, choose(view, opts, stage, move_seed)
            )
        if t.last and who:
            # All features, including actor hand size, are visible to South before the play.
            x = (
                stage // 8,
                t.owner % 2 == who % 2,
                t.last.kind in ("single", "pair"),
                len(t.hands[who]) <= 6,
                min(
                    (len(h) for i, h in enumerate(t.hands) if h and i % 2 != who % 2),
                    default=99,
                )
                <= 4,
            )
            y = (
                "pass"
                if move is None
                else "bomb"
                if move.kind in ("bomb", "flush", "four-jokers")
                else "raise"
            )
            stream.append((who, x, y))
        t.apply(move)
    return stream


def study(train, test):
    counts = defaultdict(Counter)
    for game in train:
        for seat, x, y in game:
            counts[seat, x][y] += 1

    def likelihood(seat, x, y):
        c = counts[seat, x]
        return (c[y] + 1) / (sum(c.values()) + 3)

    loss = Counter()
    total = 0
    for offset in range(0, len(test), 24):
        recent = {s: [] for s in (1, 2, 3)}
        for game in test[offset : offset + 24]:
            for actor, x, y in game:
                prob = [likelihood(seat, x, y) for seat in (1, 2, 3)]
                for size in (0, 1, 128):
                    posterior = [0.0] * 3
                    for old in recent[actor][-size:] if size else ():
                        for j, p in enumerate(old):
                            posterior[j] += math.log(p)
                    peak = max(posterior)
                    weights = [math.exp(v - peak) for v in posterior]
                    pred = sum(w * p for w, p in zip(weights, prob)) / sum(weights)
                    loss[size] -= math.log(pred)
                recent[actor].append(prob)
                total += 1
    return {
        "public_responses": total,
        "mean_log_loss": {str(k): v / total for k, v in loss.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=360)
    parser.add_argument("--test", type=int, default=240)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        train = list(
            ex.map(observations, [(91000 + i, i % 24) for i in range(args.train)])
        )
        test = list(
            ex.map(observations, [(83000 + i, i % 24) for i in range(args.test)])
        )
    print(json.dumps(study(train, test), indent=2))
