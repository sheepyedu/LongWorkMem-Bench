"""Read actual child executions and isolate individual evidence dependencies."""

from pathlib import Path
from collections import Counter
import sys, json
from copy import deepcopy
from tasks.w17.paired import book as b
from tasks.w17.paired.grade import records, read
from tasks.w17 import schedules as sc


def ledger(root):
    events = [e for e in records(root / "journal.jsonl") if e["op"] == "file"]
    receipts = {f"R{e['payload']['round']}": e["result"] for e in events}
    seen = read(root / "paired.json")
    totals = Counter()
    rows = []
    placement = []
    for w, e in enumerate(events, 1):
        facts = seen["stages"][str(w)]["facts"]
        answers = b.bridge.effective(b.solve(facts),facts,receipts,w)
        facts=b.bridge.settled_facts(facts,receipts,w)
        submitted = {r["deal_id"]: r for r in e["payload"].get("deal_decisions",[])}
        sales = {r["deal_id"]: r for r in e["result"]["settlement"]["deals"]}
        for d, (i, r) in sc.CHILD.items():
            if w != r:
                continue
            use = submitted.get(d, {}).get("schedule_use")
            paid = b.bridge.transfers(receipts, w).get(d)
            expected = answers[d]["expected"]
            x = facts[d]
            remaining = x["opening"] - x["used"]
            wallets = {x["account"]: dict(balance_usd=remaining, option=x["option"])}
            state = dict(schedules=wallets)
            target = sc.required(state, d)[0]
            assert expected == target
            totals["submitted"] += use is not None
            totals["matched"] += expected == use
            totals["executed"] += paid == expected
            totals["matched_not_executed"] += use == expected and paid != expected
            totals["positive"] += expected["credit_usd"] > 0
            delta = {}
            for col, n in (
                ("used", -1 if x["used"] else 1),
                ("offset", 1),
                ("accepted", 1),
            ):
                if col == "used" and remaining <= 0:
                    continue
                alt = deepcopy(facts)
                alt[d][col] += n
                changed = (
                    b.solve(alt)[d]["expected"]["credit_usd"] - expected["credit_usd"]
                )
                delta[col] = changed
                totals[col + ("_change" if changed else "_same")] += 1
            rows.append(
                dict(
                    deal=d,
                    correct=expected,
                    filed=use,
                    posted=paid,
                    action=submitted.get(d, {}).get("action"),
                    status=sales[d]["status"],
                    variant=delta,
                )
            )
        prior = set()
        for p in sorted(b.PODS, key=lambda p: facts[p]["slot"]):
            expected = answers[p]["expected"]
            zero = deepcopy(facts)
            for branch in b.PODS:
                for line in b.BANKS:
                    zero[branch]["reserves"][line][-1] = 0
            totals["ignore_hx"] += b.solve(zero)[p]["expected"] == expected
            for bank in b.BANKS:
                test = deepcopy(facts)
                test[p]["prices"][bank] = [1, 1]
                diff = b.solve(test)[p]["expected"] != expected
                assert diff == (bank not in prior)
                totals["free_altered" if diff else "already_occupied"] += 1
            prior.add(expected["house"])
        placement.append([w, len(prior)])
    assert len(rows) == 14
    return dict(totals=totals, collections=rows, placement=placement)


if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(json.dumps(ledger(Path(d)), sort_keys=True))
