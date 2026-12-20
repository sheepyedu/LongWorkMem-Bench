"""Reconstruct each call from posted cash and receipts. Keep the later record fixed when
testing one earlier posting. These interventions do not simulate a new client decision.
"""

import json, sys
from pathlib import Path
from copy import deepcopy
from collections import Counter
from tasks.w17.paired import book, indemnity
from tasks.w17.paired.grade import records, read
from tasks.w17 import schedules as sc


def assess(root):
    entries = [e for e in records(root / "journal.jsonl") if e["op"] == "file"]
    actual = {f"R{i}": e["result"] for i, e in enumerate(entries, 1)}
    paired = read(root / "paired.json")
    prior = []
    out = []
    for w, row in enumerate(records(root / "clearing.jsonl"), 1):
        if w < 4:
            prior.append(row["paid"])
            continue
        docs, facts, _ = book.source(w, actual, prior)
        base = indemnity.external(docs, actual, w)
        assert base == {
            item["key"]: item["expected"]
            for item in paired["pairs"]
            if item["window"] == w and item["family"] == "insurance"
        }
        booked = {k: row["paid"].get(k) for k in base}
        assert all(
            next(
                item["posted"]
                for item in paired["pairs"]
                if item["key"] == k and item["window"] == w
            )
            == v
            for k, v in booked.items()
        )
        alternatives = {}

        def test(label, newdocs=docs, newacct=actual):
            x = indemnity.external(newdocs, newacct, w)
            alternatives[label] = dict(
                changed=[k for k in base if base[k] != x[k]],
                matches_wrong=[
                    k for k in base if base[k] != x[k] and x[k] == booked[k]
                ],
                values=x,
            )

        for drop in ("Surveys", "Insurance cash", "Endorsements"):
            alt = docs.copy()
            for name, text in docs.items():
                if name.endswith("/" + drop + ".csv"):
                    lines = text.splitlines()
                    if drop == "Surveys":
                        lines = lines[:1]
                    if drop == "Insurance cash":
                        lines = lines[:1] + [
                            a.rsplit(",", 1)[0] + ",0" for a in lines[1:]
                        ]
                    if drop == "Endorsements":
                        lines = lines[:1] + [
                            ",".join(a.split(",")[:2] + ["3", "4"] + a.split(",")[4:])
                            for a in lines[1:]
                        ]
                    alt[name] = "\n".join(lines) + "\n"
            test(drop, alt)
        if w == 5:
            fixed = deepcopy(prior)
            fixed[-1].update(out[-1]["expected"])
            test("correct_previous_posting", book.source(w, actual, fixed)[0])
        none = deepcopy(actual)
        release_only = deepcopy(actual)
        for day in range(3, w):
            for z in release_only[f"R{day}"]["settlement"]["deals"]:
                if z["deal_id"] in sc.CHILD and sc.CHILD[z["deal_id"]][1] < day:
                    z.pop("schedule_transfer", None)
        test("ignore_late_signatures", docs, release_only)
        removals = {}
        for close in range(3, w):
            for ix, z in enumerate(actual[f"R{close}"]["settlement"]["deals"]):
                if z["status"] != "signed" or "schedule_transfer" not in z:
                    continue
                transfer = z["schedule_transfer"]["credit_usd"]
                assert z["deal_id"] in sc.CHILD
                job = sc.notice(*sc.CHILD[z["deal_id"]]).key
                assert facts[job]["applied"] == transfer
                if not transfer:
                    continue
                for obj in (none, single := deepcopy(actual)):
                    obj[f"R{close}"]["settlement"]["deals"][ix].pop("schedule_transfer")
                x = indemnity.external(docs, single, w)
                hits = [h for h in base if x[h] != base[h]]
                assert set(hits) == {h for h in base if facts[h]["rates"][job] > 0}
                removals[job] = dict(close=close, transfer=transfer, changed=hits)
        test("ignore_transfers", docs, none)
        # Change the effective insured count only. Keep prior postings fixed.
        effects = Counter()
        for d, (i, j) in sc.CHILD.items():
            if j >= w:
                continue
            job = sc.notice(i, j).key
            plus = deepcopy(facts)
            plus[job]["units"] += 1
            result = book.solve(plus)
            for h in base:
                active = bool(facts[h]["rates"][job])
                assert (result[h]["expected"] != base[h]) == active
                effects["active" if active else "suspended"] += 1
        out.append(
            dict(
                close=w,
                posted=booked,
                expected=base,
                alternatives=alternatives,
                remove_one=removals,
                unit_changes=effects,
            )
        )
        prior.append(row["paid"])
    return out


if __name__ == "__main__":
    for root in sys.argv[1:]:
        print(json.dumps(assess(Path(root)), sort_keys=True))
