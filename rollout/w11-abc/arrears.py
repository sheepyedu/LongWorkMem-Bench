"""Reprice historical clearing periods and compare structured rival explanations."""

import sys
import json
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w11.abc import book as b, riders


def analyze(d):
    out = []
    counts = Counter()
    for n, h in enumerate(d["history"], 1):
        if n < 2:
            continue
        prev = d["history"][n - 2]
        history = [r for r in d["journal"] if r["window"] < n]
        recalculated = riders.targets(n, history, prev["held"])
        cert = {(m, k): s for m, k, s in b.certificates()}
        for name in riders.accounts(n):
            m = name[len(riders.PREFIX) :]
            case = h["targets"][name]
            f = case["facts"]
            assert case == recalculated[name]
            amounts = f["movements"]
            prices = f["rates"]
            current = str(n - 1)
            prior_held = 0
            if n > 2:
                before = prev["targets"][name]
                prior_held = before["facts"]["held"] + before["expect"]
            original = {
                p: {k: riders.active(int(p) + 1)[p, cert[m, k]][4] for k in b.BOOKS}
                for p in amounts
            }
            calendar = {p: prices[current] for p in amounts}
            days = {
                p: sum(riders.cents(x, prices[p][k]) for k, x in values.items())
                for p, values in amounts.items()
            }
            total = sum(days.values())
            wanted = total - f["held"]
            assert wanted == case["expect"]
            rivals = dict(
                first_rates=riders.due(dict(f, rates=original)),
                last_rates=riders.due(dict(f, rates=calendar)),
                full_prior=total - prior_held,
                latest_only=days[current],
                no_deposit=total,
            )
            rivals["once"] = (
                sum(
                    riders.cents(
                        sum(prices[p][k] * x for k, x in amounts[p].items()), 1
                    )
                    for p in amounts
                )
                - f["held"]
            )
            got = h["booked"].get(name)
            earlier = h["observations"][name]
            counts["correct"] += wanted == got
            counts["missing"] += got is None
            for key, z in rivals.items():
                counts[key + "_same" if z == wanted else key + "_different"] += 1
                counts[key + "_match"] += z != wanted and z == got
            out.append(
                dict(
                    n=n,
                    member=name,
                    first=earlier["first"],
                    daily=days,
                    held=f["held"],
                    paid=got,
                    due=wanted,
                    alternatives=rivals,
                )
            )
    return dict(counts=counts, items=out)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(Path(path).name, json.dumps(analyze(json.loads(Path(path).read_bytes()))))
