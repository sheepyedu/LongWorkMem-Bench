"""Counterfactual bookkeeping. Change one draw on a balanced form, keep later orders fixed."""

from copy import deepcopy
from collections import Counter
from pathlib import Path
import sys
import json
from review import read, rows

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond as b, pool
from tasks.w8.continuity.business import assessment
from tasks.w8.records import verify


def isolate(h, acts, lot, wanted):
    bank = b.BA[lot.case]
    row = next(
        (a for a in acts if a["op"] == "file_entry" and a["entity"] == lot.entity), None
    )
    if not row:
        return None
    old = b.money(row["result"]["reserve_used_usd"])
    paid = b.money(row["result"]["program_paid_usd"])
    gross = old + paid
    if wanted == old or gross < wanted:
        return None
    # This is a hypothetical balanced ledger journal, not an additional accepted submission.
    new = deepcopy(row)
    new["args"].update(
        reserve_draw_usd=b.usd(wanted), program_duty_usd=b.usd(gross - wanted)
    )
    new["result"].update(
        reserve_used_usd=b.usd(wanted), program_paid_usd=b.usd(gross - wanted)
    )
    assert 0 <= wanted <= b.money(assessment(lot, acts)["available"])
    journal = [new if a is row else a for a in acts]
    targets = b.opening(h["version"], h["shift"], journal, h["initial"])
    affected = {}
    for k, v in targets.items():
        a = h["actual"][k]
        delta = v["expected"] - a["expected"]
        if delta:
            affected[k] = dict(
                delta=delta, was=a["C"], now=int(a["actual"] == v["expected"])
            )
    assert (
        affected[bank]["delta"] == old - wanted and pool.ACCOUNTS[bank] not in affected
    )
    return affected


def examine(path):
    h = read(path)["history"]
    acts, _ = verify(Path(path).with_suffix(""))
    entries = {a["entity"]: a for a in acts if a["op"] == "file_entry"}
    report = []
    totals = Counter()
    for lot in b.LOTS:
        legal = assessment(lot, acts)
        booking = entries.get(lot.entity)
        draw = b.money(booking["result"]["reserve_used_usd"]) if booking else None
        opening = h[lot.shift - 1]["actual"][lot.entity]
        cash = b.money(booking["result"]["program_paid_usd"]) if booking else None
        assert opening["expected"] == b.money(legal["available"])
        wanted = b.money(legal["draw"])
        right = draw == wanted
        totals["filed"] += int(booking is not None)
        totals["cash"] += int(cash == b.money(legal["due"]))
        totals["draw"] += int(right)
        totals["positive_due"] += int(wanted > 0)
        totals["positive_draw"] += int(right and wanted > 0)
        totals["open_and_draw"] += int(right and opening["C"])
        totals["open_but_wrong_draw"] += int(not right and opening["C"])
        effect = None
        if not right and lot.shift < len(h) and h[0]["version"] >= 2:
            effect = isolate(h[lot.shift], acts, lot, wanted)
            if effect:
                totals["balanced_changes"] += 1
                totals["pc_changed"] += sum(k.startswith("PC-") for k in effect)
        report.append(
            dict(
                shift=lot.shift,
                id=lot.entity,
                draw=draw,
                due=wanted,
                paid=cash,
                expected_cash=b.money(legal["due"]),
                next_ledger=effect,
            )
        )
    for p in rows(h):
        fam = p["family"]
        if p["A"] and not p["C"]:
            totals[
                fam + "_facts_ok_missing"
                if p["actual"] is None
                else fam + "_facts_ok_wrong"
            ] += 1
        if p["B"]:
            first = h[p["window"] - 1]
            if any(
                first["evidence"][p["first"]][k]["kind"] == "tool_dict"
                for k in first["paths"][p["key"]]
            ):
                totals["typed_decisions"] += 1
    return dict(totals=dict(totals), items=report)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(arg, json.dumps(examine(arg)["totals"], sort_keys=True))
