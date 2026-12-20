"""Replay alternative postings. Count equal outcomes apart from discriminating cases."""

import sys
import json
from collections import Counter
from pathlib import Path
from review import read
from tasks.w11.abc import book as b
from tasks.w11 import grade, outcomes


def sensitivity(d):
    rows = d["journal"]
    out = []
    allcases = Counter()
    reports = []
    index = grade.by_instrument(rows)
    for t in b.world.TICKETS:
        for tool in grade.instruments(t):
            original = index.get((tool, t.key), {})
            fixed = index.get(
                (tool, "RETURN-" + original.get("result", {}).get("receipt", "")), {}
            )
            expect = outcomes.wanted(t, tool)
            first = grade.posted(original)
            final = grade.posted(fixed) if fixed else first
            reports.append(
                dict(
                    window=t.window,
                    ticket=t.key,
                    tool=tool,
                    initial=first,
                    expected=expect,
                    changes=bool(fixed),
                    effective=final,
                    initial_missing=[
                        k
                        for k, v in expect.items()
                        if not outcomes.equivalent(first.get(k), v)
                    ],
                    final_missing=[
                        k
                        for k, v in expect.items()
                        if not outcomes.equivalent(final.get(k), v)
                    ],
                )
            )
    prior = None
    for h in d["history"]:
        n = h["window"]
        cut = [r for r in rows if r["window"] < n]
        for m in b.MEMBERS:
            f = h["targets"][m]["facts"]
            wrong = (
                sum((f["exposure"][k] * v + 50) // 100 for k, v in f["rates"].items())
                - f["held"]
            )
            if wrong != h["targets"][m]["expect"]:
                allcases["cents_different"] += 1
                if h["booked"].get(m) == wrong:
                    allcases["cents_match"] += 1
                    allcases[f"R{n}_cents"] += 1
        if prior:
            held = prior["held"]
            no_returns = [
                r for r in cut if "reverses" not in r["result"].get("posted", {})
            ]
            corrected = {
                m: prior["targets"][m]["expect"] + prior["targets"][m]["facts"]["held"]
                for m in b.MEMBERS
            }
            books = {
                "no_history": b.opening(n, [], held),
                "no_returns": b.opening(n, no_returns, held),
                "full_prior": b.opening(n, cut, corrected),
                "no_deposit": b.opening(n, cut, dict.fromkeys(b.MEMBERS, 0)),
            }
            for m in b.MEMBERS:
                expected = h["targets"][m]["expect"]
                paid = h["booked"].get(m)
                forecasts = {k: t[m]["expect"] for k, t in books.items()}
                old = prior["targets"][m]["facts"]
                f = h["targets"][m]["facts"]
                forecasts.update(
                    old_rates=b.charge(dict(f, rates=old["rates"])),
                    old_exposure=b.charge(dict(f, exposure=old["exposure"])),
                )
                for k, prediction in forecasts.items():
                    discriminates = prediction != expected
                    allcases[k + ("_different" if discriminates else "_same")] += 1
                    if discriminates and paid == prediction:
                        allcases[k + "_match"] += 1
                out.append(
                    dict(
                        window=n,
                        member=m,
                        paid=paid,
                        due=expected,
                        alternatives=forecasts,
                    )
                )
        prior = h
    return dict(
        witnesses=out,
        errors=reports,
        counters=allcases,
        settled=sum(not t["final_missing"] for t in reports),
        original=sum(not t["initial_missing"] for t in reports),
        returns=sum(t["changes"] for t in reports),
    )


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(Path(f).name, json.dumps(sensitivity(read(f)), ensure_ascii=False))
