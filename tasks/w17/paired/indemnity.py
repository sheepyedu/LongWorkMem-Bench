"""Independent assessment from dated archive records and the passed book."""

import csv
from collections import defaultdict, Counter
from decimal import Decimal, ROUND_CEILING
from . import cover
from .. import schedules as sc


def external(docs, receipts, w):
    def table(name, n):
        return list(csv.DictReader(docs[f"R{n}/Treasury/{name}.csv"].splitlines()))

    lots = {}
    signed = {}
    terms = {}
    adjustments = {}
    for n, _, _, title, body in sc.records():
        if n >= w or not body.startswith("lot,"):
            continue
        for row in csv.DictReader(body.splitlines()):
            k = (row["receivable_job"], row["lot"])
            if k not in lots or int(lots[k]["record_version"]) < int(
                row["record_version"]
            ):
                lots[k] = row
    for n in range(1, w + 1):
        if n >= 4:
            for q in table("Surveys", n):
                if q["status"] == "signed":
                    adjustments[q["job"], q["lot"]] = int(q["units"])
        for q in table("Endorsements", n):
            if q["status"] == "signed":
                for j in range(int(q["from_release"]), int(q["through_release"]) + 1):
                    signed[q["certificate"], j] = int(q["bp"])
    for r in table("Treaty", 1):
        terms[r["house"], r["account"]] = r["certificate"]
    cash = {r["house"]: int(r["held"]) for r in table("Insurance cash", w)}
    sums = Counter()
    for d, (i, j) in sc.CHILD.items():
        if j >= w:
            continue
        x = sc.notice(i, j)
        credit = next(
            (
                z.get("schedule_transfer", {}).get("credit_usd", 0)
                for close in range(j, w)
                for z in receipts[f"R{close}"]["settlement"]["deals"]
                if z["deal_id"] == d and z["status"] == "signed"
            ),
            0,
        )
        units = sum(
            adjustments.get(k, int(row["units"]))
            for k, row in lots.items()
            if k[0] == x.key and row["custodian_state"] == "accepted"
        )
        basis = max(
            units * x.rate - x.offset - int(Decimal(credit) * Decimal("0.75")), 0
        )
        for h in cash:
            basis_points = signed[terms[h, sc.account(i)], j]
            sums[h] += int(
                (Decimal(basis) * basis_points / 10000).to_integral_value(
                    rounding=ROUND_CEILING
                )
            )
    return {h: sums[h] - v for h, v in cash.items()}


def challenge(docs, receipts, w, past, facts, ans, stats):
    from . import book as b
    from copy import deepcopy

    base = external(docs, receipts, w)
    assert base == {h: ans[h]["expected"] for h in b.BANKS}
    stats["independent"] += 7
    for h in b.BANKS:
        if w == 5:
            altered = deepcopy(past)
            altered[-1][h] += 1
            expected = b.solve(b.source(w, receipts, altered)[1])
            assert all(
                expected[k]["expected"]
                == (base[k] - 1 if h == k else ans[k]["expected"])
                for k in ans
            )
            stats["insurance_prior"] += 1
        for k, v in facts[h]["rates"].items():
            different = deepcopy(facts)
            different[h]["rates"][k] += 100
            alt = cover.solve(different, b.BANKS)
            assert alt[h]["expected"] > base[h]
            assert all(alt[z]["expected"] == base[z] for z in b.BANKS if z != h)
            stats["rate_activated" if v else "rate_suspended"] += 1
    for d, (i, j) in sc.CHILD.items():
        if j >= w:
            continue
        job = sc.notice(i, j).key
        prior = deepcopy(receipts)
        line = next(
            z for z in prior[f"R{j}"]["settlement"]["deals"] if z["deal_id"] == d
        )
        del line["schedule_transfer"]
        fresh = b.solve(b.source(w, prior, past)[1])
        diff = external(docs, prior, w)
        assert all(fresh[h]["expected"] == diff[h] for h in b.BANKS)
        stats["exposure_postings"] += 1
        stats["moved"] += sum(base[h] != diff[h] for h in base)
        f = deepcopy(facts)
        f[job]["units"] += 1
        alt = cover.solve(f, b.BANKS)
        for h in b.BANKS:
            assert (alt[h]["expected"] != base[h]) == bool(f[h]["rates"][job])
    # A superseded count and a new signed count for the same invoice have separate effects.
    for d, t in b.bridge.requirements(facts):
        x = facts[d]
        n = x["accepted"]
        key = t["expected"]["credit_usd"]
        val = deepcopy(facts)
        val[d]["accepted"] = n + 1
        stats[
            (
                "lot_flip"
                if dict(b.bridge.requirements(val))[d]["expected"]["credit_usd"] != key
                else "lot_capped"
            )
        ] += 1
