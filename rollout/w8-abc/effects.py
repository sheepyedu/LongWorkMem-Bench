"""Test wrong formulas only where they predict different values from the official book."""

from collections import Counter
from pathlib import Path
import sys
import json
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond as b, facts, pool, duty


def diagnose(data):
    recent = {}
    initial = {key: rate for _, key, _, _, _, rate in pool.letters(1)}
    report = []
    totals = Counter()
    for h in data["history"]:
        sh = h["shift"]
        for issue, key, start, end, status, rate in pool.letters(sh):
            if status == "signed":
                recent[key] = (start, end, rate)
        try:
            sheet = json.loads(h["sheet"], object_pairs_hook=facts.load_pairs)
        except ValueError:
            sheet = {}

        def transpose(v):
            if type(v) is not dict:
                return
            weights = v.get("weights")
            if (
                type(weights) is dict
                and weights
                and all(p.isdigit() and isinstance(q, dict) for p, q in weights.items())
            ):
                updated = {}
                for p, q in weights.items():
                    for col, value in q.items():
                        updated.setdefault(col, {})[p] = value
                v["weights"] = updated
            for q in v.values():
                transpose(q)

        transpose(sheet)
        rescored = facts.answers(h["targets"], sheet)
        for k, result in h["actual"].items():
            target = h["targets"][k]
            f = target["facts"]
            first = h["observations"][k]["first"]

            def compare(reason, pred):
                if pred == result["expected"]:
                    return
                totals[reason + "_differ"] += 1
                if pred != result["actual"]:
                    return
                totals[reason] += 1
                report.append(
                    dict(
                        shift=sh, key=k, hypothesis=reason, prediction=pred, first=first
                    )
                )

            if k.startswith("BA-"):
                charge = sum(f["units"][j] * rate for j, rate in f["prices"].items())
                compare(
                    "pooled_units",
                    result["expected"]
                    - charge
                    + sum(f["units"].values()) * sum(f["prices"].values()),
                )
                compare("fees_only", charge)
            if k.startswith("PC-"):
                lagged = partial = value = original = -b.money(f["held"])
                for name in f["shares"]:
                    other, n = name.split("/")
                    key = next(
                        key
                        for key, _, pc, bank in pool.register()
                        if pc == k and other == bank
                    )
                    original += (
                        (b.money(f["draws"][name]) + 100 * f["volume"][name])
                        * initial[key]
                        + 5000
                    ) // 10000
                    wrong_draw = (
                        b.money(
                            h["leaves"][f"return/{n}/{other}"]["body"].split(",")[-1]
                        )
                        if n != "1"
                        else 0
                    )
                    lagged += (
                        (wrong_draw + 100 * f["volume"][name]) * f["shares"][name]
                        + 5000
                    ) // 10000
                    partial += (
                        (
                            (wrong_draw if int(n) == sh - 1 else 0)
                            + 100 * f["volume"][name]
                        )
                        * f["shares"][name]
                        + 5000
                    ) // 10000
                    start, end, rate = recent[key]
                    if start <= int(n) <= end:
                        value += (
                            (b.money(f["draws"][name]) + 100 * f["volume"][name]) * rate
                            + 5000
                        ) // 10000
                compare("newest_before_scope", value)
                compare("initial_only", original)
                compare("wrong_receipt", lagged)
                compare("two_wrong_receipts", partial)
            if not k.startswith("DC-"):
                continue
            if all(rescored[k].values()) and not all(h["marks"][k].values()):
                totals["transpose_gain"] += 1
                report.append(
                    dict(shift=sh, key=k, hypothesis="transpose_gain", first=first)
                )
            if result["actual"] is None:
                continue
            gross = result["expected"] + result["draw_expected"]
            if gross == result["actual"] + result["draw_actual"]:
                totals["gross_ok"] += 1
                if not result["C"]:
                    totals["gross_ok_split_wrong"] += 1
            if "grant" not in f:
                available = duty.D(h["actual"][target["shipment"]]["expected"]) / 100
                paid, draw = duty.solve(dict(f, grant="none"), available)
                if draw:
                    compare("draw_without_concession", paid)
    return dict(totals=dict(totals), events=report)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path, json.dumps(diagnose(read(path))))
