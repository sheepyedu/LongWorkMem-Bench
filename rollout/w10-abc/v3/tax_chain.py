"""Conditional propagation on observed filings. Keep cash and accrual comparisons separate."""

from tasks.w10.paired.market import p, ct
from pathlib import Path
from collections import defaultdict
from copy import deepcopy
import sys, json


def review(commits):
    old, amended = p.positions(commits, 2), p.positions(commits, 3)
    final = p.positions(commits, 5)
    actualnet = defaultdict(int)
    fixed = deepcopy(commits)
    items = []
    for k, t in p.trades().items():
        start = p.open_posting(old.get(k))
        target = p.adjustment(t, start)
        post = amended[k]["metrics"]
        issued = p.settled(start, amended[k])
        actualnet[t.parent] -= issued["gross_usd"] + issued["vat_paid_usd"]
        actualnet[t.recipient] += issued["gross_usd"]
        p.positions(fixed, 3)[k]["metrics"] = target
        truth = p.examination(t, start, amended[k])
        alt = p.examination(t, start, dict(metrics=target))
        got = final.get(k, {}).get("metrics", {})
        items.append(
            dict(
                key=k,
                in_time=t.in_time,
                starting=start["gross_usd"],
                correct=target,
                posted=post,
                amended_matches_start=issued["gross_usd"] == start["gross_usd"],
                expected=truth[1],
                fixed=alt[1],
                answered=got,
                gap_ok=got.get("gross_gap_usd") == truth[1]["gross_gap_usd"],
            )
        )
    official = p.closing(commits, reviewed=True)[0]
    resolved = p.closing(fixed, reviewed=True)[0]
    filed = next(a["countries"] for a in commits[3] if a["action"] == "close_portfolio")
    nations = {}
    for geo in p.COUNTRIES:
        v = official[geo]
        assert v["net_income_usd"] == resolved[geo]["net_income_usd"]
        nations[geo] = dict(
            actual_as_target=actualnet[geo],
            required=v["net_income_usd"],
            submitted=filed[geo]["net_income_usd"],
            actual_vat=v["vat_paid_usd"],
            vat_after_correction=resolved[geo]["vat_paid_usd"],
        )
    return dict(items=items, countries=nations)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        root = Path(path)
        commits = [
            json.loads(row)["payload"]["actions"]
            for row in (root / "journal.jsonl").read_text().splitlines()
            if json.loads(row)["event"] == "commit"
        ]
        assert len(commits) == 5
        data = review(commits)
        target = root / "tax_chain.json"
        if target.exists():
            assert data == json.loads(target.read_bytes())
        else:
            target.write_bytes(ct.wire(data))
        country = list(data["countries"].values())
        wrong = [
            r
            for r in data["items"]
            if r["correct"]["amended_gross_usd"] != r["posted"]["amended_gross_usd"]
        ]
        print(
            path,
            len(wrong),
            sum(not i["in_time"] and i["amended_matches_start"] for i in wrong),
            sum(i["gap_ok"] for i in wrong),
            sum(i["submitted"] == i["actual_as_target"] for i in country),
            sum(i["actual_vat"] != i["vat_after_correction"] for i in country),
        )
