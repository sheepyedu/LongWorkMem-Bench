"""Resolve releases with the actual date of each register, with and without offsets."""

import sys, json, csv
from pathlib import Path
from collections import Counter, defaultdict
from tasks.w17.common import read
from tasks.w17.paired.grade import records
from tasks.w17 import schedules as sc


def archive(case):
    table = defaultdict(list)
    for d in range(1, 5):
        for f in (case / "sealed" / f"R{d}").rglob("us-*.md"):
            for line in f.read_text().splitlines():
                if not line.startswith("LN-"):
                    continue
                lot, job, units, state, version = line.split(",")
                table[job].append((lot, int(version), int(units), state, d))
    return table


def view(rows):
    latest = {}
    for lot, v, z, state, d in rows:
        if v > latest.get(lot, (0,))[0]:
            latest[lot] = (v, z, state)
    return sum(q for _, q, label in latest.values() if label == "accepted")


def check(table, root):
    answer = read(root / "paired.json")
    papers = read(root / "receipt.json")
    files = [e["payload"] for e in records(root / "journal.jsonl") if e["op"] == "file"]
    receipts = {
        r["payload"]["round"]: r["result"]
        for r in records(root / "journal.jsonl")
        if r["op"] == "file"
    }
    totals = Counter()
    rows = []
    for deal, (i, w) in sc.CHILD.items():
        f = dict(answer["stages"][str(w)]["facts"][deal])
        for entry in receipts[w]["settlement"]["deals"]:
            if entry["status"] != "signed" or entry["deal_id"] >= deal:
                continue
            x = entry.get("schedule_receipt", {})
            y = entry.get("schedule_transfer", {})
            if x.get("account") == f["account"]:
                f.update(opening=x["opening_usd"], option=x["option"])
            if y.get("account") == f["account"]:
                f["used"] += y["credit_usd"]
        sheet = papers[str(w)]["worksheet"].get(deal, {})
        order = next(
            (o for o in files[w - 1]["deal_decisions"] if o["deal_id"] == deal), {}
        )
        paid = order.get("schedule_use", {}).get("credit_usd")
        layers = [r for r in table[f["job"]] if r[-1] <= w]
        full = view(layers)
        current = view([r for r in layers if r[-1] == w])
        assert len(layers) == 56 and full == f["accepted"] and current != full
        cap = (
            f["opening"] - f["used"]
            if f["option"] == "pooled" or f["scope"] == f["original"]
            else 0
        )

        def apply(count, deduct=True):
            return min(cap, max(0, count * f["rate"] - deduct * f["offset"]))

        possibilities = {
            k: apply(q, sub)
            for k, q, sub in [
                ("proper", full, True),
                ("current", current, True),
                ("no_offset", full, False),
                ("both", current, False),
            ]
        }
        assert (
            possibilities["proper"]
            == next(i for i in answer["pairs"] if i["key"] == deal)["expected"][
                "credit_usd"
            ]
        )
        for k, q in possibilities.items():
            totals[f"{w}_{k}"] += q == paid
        for k, q in [("all", full), ("current", current)]:
            totals[f"{w}_A_{k}"] += sheet.get("accepted") == q
        rows.append(
            dict(
                deal=deal,
                all_units=full,
                current_units=current,
                booked_on_entry=f["used"],
                remaining=cap,
                A=sheet.get("accepted"),
                submitted=paid,
                calculated=possibilities,
            )
        )
    return dict(totals=totals, rows=rows)


if __name__ == "__main__":
    table = archive(Path(sys.argv[1]))
    for d in sys.argv[2:]:
        print(json.dumps(check(table, Path(d)), sort_keys=True))
