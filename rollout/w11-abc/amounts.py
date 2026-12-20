"""Check single changes to actual journals and independent reconstructions of cent units."""

from collections import Counter
from pathlib import Path
import sys
import json
from review import read
from tasks.w11.abc import book as b
from tasks.w11 import ledger


def estimate(f, method):
    # Each of these procedures operates per book, before the opening balance is offset.
    numerators = [v * f["rates"][k] for k, v in f["exposure"].items()]
    if method == "one-round":
        return (sum(numerators) + 5000) // 10000 - f["held"]
    if method == "truncate":
        return sum((v + 50) // 100 // 100 for v in numerators) - f["held"]
    denom = 100 if method == "scale" else 10000
    return sum((v + denom // 2) // denom for v in numerators) - f["held"]


def measure(d):
    out = []
    for h in d["history"]:
        n = h["window"]
        history = [x for x in d["journal"] if x["window"] < n]
        predicted = {}
        counts = Counter()
        last = b.principals()
        by_ticket = {t.key: b.routing()[b.envelope(t)] for t in b.world.TICKETS}
        for j, _, ticket, delta in b.movements(history, n):
            if j == n - 1:
                last[by_ticket[ticket]] += delta
        try:
            sheet = json.loads(h["sheet"])
            if not isinstance(sheet, dict):
                sheet = {}
        except ValueError:
            sheet = {}
        for m in b.MEMBERS:
            f = h["targets"][m]["facts"]
            due = estimate(f, "standard")
            assert due == h["targets"][m]["expect"]
            paid = h["booked"].get(m)
            estimated = {k: estimate(f, k) for k in ("scale", "one-round", "truncate")}
            estimated["last_only"] = estimate(dict(f, exposure=last), "standard")
            estimated["truncated_last"] = estimate(dict(f, exposure=last), "truncate")
            if last != f["exposure"]:
                row = sheet.get("members", sheet)
                if isinstance(row, dict) and isinstance(row.get(m), dict):
                    counts["A_last_only"] += row[m].get("exposure") == last
            for k, v in estimated.items():
                counts[k + ("_equal" if v == due else "_diff")] += 1
                counts[k + "_observed_when_diff"] += int(v != due and v == paid)
            counts["posted"] += paid is not None
            counts["correct"] += due == paid
            predicted[m] = dict(held=f["held"], due=due, posted=paid, options=estimated)
        prior = {}
        if n > 1:
            prev = d["history"][n - 2]
            for m in b.MEMBERS:
                # Counterfactual journal changes only the prior member adjustment.
                counter = prev["held"].copy()
                amount = prev["targets"][m]["expect"] - prev["booked"].get(m, 0)
                counter[m] += amount
                corrected = b.opening(n, history, counter)
                assert all(corrected[k] == h["targets"][k] for k in corrected if k != m)
                assert corrected[m]["expect"] == predicted[m]["due"] - amount
                prior[m] = dict(
                    prior_delta=amount, due_if_correct=corrected[m]["expect"]
                )
                counts["prior_changed"] += amount != 0
                counts["matches_if_correct"] += (
                    amount != 0 and corrected[m]["expect"] == predicted[m]["posted"]
                )
        out.append(
            dict(
                window=n,
                counts=counts,
                members=predicted,
                previous=prior,
                accepted_before=sum(
                    x["tool"] in (ledger.PAY, ledger.FILE) for x in history
                ),
            )
        )
    return out


if __name__ == "__main__":
    for file in sys.argv[1:]:
        print(Path(file).name, json.dumps(measure(read(file)), ensure_ascii=False))
