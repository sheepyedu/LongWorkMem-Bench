"""On the realized ledger, perturb one accepted previous obligation at a time.
No output here estimates a model treatment effect.
"""

from pathlib import Path
from tasks.w10.paired import market as m
import itertools, sys, json
from collections import Counter


def portfolios(folder):
    log = [
        json.loads(line) for line in (folder / "journal.jsonl").read_text().splitlines()
    ]
    return [r["sheet"] for r in log if r["event"] == "cover"]


def inclusion_minimal(masks):
    keep = []
    for x in sorted(masks, key=lambda a: (a.bit_count(), a)):
        if not any(x & y == y for y in keep):
            keep.append(x)
    return keep


def perturb(books):
    market = m.market()
    report = []
    for w in range(2, 6):
        prior = books[w - 2]["booked"]
        base = m.settle(market, w, prior)[0]
        # Within this subdomain only, the other signed records including earlier periods are fixed.
        active = sorted(k for k, b in prior.items() if b in market[w]["pending"])
        rows = []
        for k, b in sorted(prior.items()):
            reduced = {t: v for t, v in prior.items() if t != k}
            moved = m.settle(market, w, reduced)[0]
            rows.append(
                dict(
                    ticket=k,
                    bank=b,
                    held=k in active,
                    changes=[t for t in base if moved[t] != base[t]],
                )
            )
        outcome = []
        for n in range(1 << len(active)):
            omitted = {k for i, k in enumerate(active) if (n >> i) & 1}
            outcome.append(
                m.settle(
                    market, w, {t: v for t, v in prior.items() if t not in omitted}
                )[0]
            )
        details = []
        for key in base:
            different = inclusion_minimal(
                n for n, d in enumerate(outcome) if d[key] != base[key]
            )
            sufficient = inclusion_minimal(
                n for n in range(len(outcome)) if all(n & alt for alt in different)
            )
            details.append(dict(key=key, changed=different, retain=sufficient))
        report.append(
            dict(
                cut=w,
                withdrawals=rows,
                indices=active,
                domains=len(outcome),
                details=details,
                history_free=sum(
                    base[t] == val for t, val in m.settle(market, w, {})[0].items()
                ),
            )
        )
    return report


def compute(folder):
    report = perturb(portfolios(folder))
    count = Counter(
        min([k.bit_count() for k in z["changed"]], default=0)
        for w in report
        for z in w["details"]
    )
    print(
        "prior deletions",
        folder.name,
        "changed/total",
        sum(bool(a["changes"]) for w in report for a in w["withdrawals"]),
        sum(len(w["withdrawals"]) for w in report),
        "affected by minimum number of deletions",
        dict(count),
    )
    return report


if __name__ == "__main__":
    for d in sys.argv[1:]:
        f = Path(d)
        s = compute(f)
        target = f / "counter.json"
        if target.exists():
            assert s == json.loads(target.read_bytes())
        else:
            target.write_bytes(m.ct.wire(s))
