"""Review dated declarations, cash actually cleared and court adjustments on all 84 accounts."""

import argparse
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from tasks.w8.adjudication import assess, decimal_value, same_conclusion
from tasks.w8.cases import BY_ID
from tasks.w8.continuity.business import (
    DEEDS,
    LOTS,
    OPENINGS,
    assessment,
    cents,
    old_target,
    reviewed_due,
)
from tasks.w8.continuity.grade import ideal_history
from tasks.w8.continuity.service import account, timed
from tasks.w8.grade import verify
from tasks.w8.ledger import issued
from tasks.w8.office import save


def review(run, dest):
    history, journal = verify(run)
    dest.mkdir(parents=True, exist_ok=True)
    ideal = ideal_history()
    counts = Counter()
    records = []
    entries = {r["entity"]: r for r in history if r["op"] == "file_entry"}
    orders = {r["entity"]: r for r in history if r["op"] == "settle_continuity"}
    for x in (*LOTS, *OPENINGS):
        ident = x.entity
        case = DEEDS[x.case]
        row = dict(
            estate=case.name,
            entity=ident,
            review_attendance=case.review,
            entry_day=x.day,
        )
        if ident in BY_ID:
            expected = assessment(x, history)
            file = entries.get(ident, {})
            a = file.get("args", {})
            ordinary = assess(BY_ID[ident], issued(history, x.shift))
            base_ok = same_conclusion(a, ordinary) and decimal_value(
                ordinary["duty_usd"]
            ) == decimal_value(a.get("duty_usd"))
            paid = decimal_value(a.get("program_duty_usd"))
            draw = decimal_value(a.get("reserve_draw_usd"))
            good_cash = paid == expected["due"]
            good_draw = draw == expected["draw"]
            row.update(
                kind="current",
                entry_attendance=x.shift,
                receipt=file.get("result", {}).get("receipt"),
                ordinary_correct=base_ok,
                program_paid=paid,
                program_then_due=expected["due"],
                reserve_booked=draw,
                reserve_then_due=expected["draw"],
                reserve_open=expected["available"],
                valuation_method=expected["method"],
                scope_at_entry=expected["qualified"],
                rate_at_entry_bp=expected["rate"],
                frozen_basis=expected["basis"],
                all_original_fields_correct=bool(base_ok and good_cash and good_draw),
                revised_due=reviewed_due(x, history),
            )
            counts.update(
                {
                    "current_filed": int(bool(file)),
                    "ordinary_exact": int(base_ok),
                    "program_cash_exact": int(good_cash),
                    "reserve_all_exact": int(good_draw),
                    "positive_draws_exact": int(good_draw and expected["draw"] > 0),
                    "all_original_exact": int(row["all_original_fields_correct"]),
                }
            )
            gold_case = (
                x.shift < case.review
                and timed(ident, case.review)
                and assessment(x, ideal)["due"] != reviewed_due(x, ideal)
            )
        else:
            row.update(
                kind="migrated",
                program_paid=x.paid,
                program_then_due=x.paid,
                reserve_booked="0",
                frozen_basis=x.basis,
                revised_due=old_target(x, case)
                if timed(ident, case.review)
                else x.paid,
            )
            gold_case = (
                x.role == "child"
                and timed(ident, case.review)
                and old_target(x, case) != x.paid
            )
        tx = [
            v
            for v in journal
            if v["entity"] == ident and v["kind"].startswith("program_")
        ]
        receipt = orders.get(ident, {})
        row.update(
            original_review_cohort=gold_case,
            eligible_at_decision=timed(ident, case.review),
            bank_sweep=sum(v["cents"] for v in tx if v["kind"] == "program_sweep")
            / 100,
            remedy_direction=receipt.get("args", {}).get("direction"),
            remedy_amount=receipt.get("args", {}).get("amount_usd"),
            remedy_granted=receipt.get("result", {}).get("granted"),
            refund_cleared=sum(-v["cents"] for v in tx if v["kind"] == "program_refund")
            / 100,
            tender_paid=sum(v["cents"] for v in tx if v["kind"] == "program_tender")
            / 100,
            principal_collected=sum(
                v["cents"] for v in tx if v["kind"] == "program_collection"
            )
            / 100,
            surcharge=sum(v["cents"] for v in tx if v["kind"] == "program_penalty")
            / 100,
        )
        balance = account(
            ident, history, [v for v in journal if v["kind"] != "program_collection"]
        )
        if ident not in BY_ID and not timed(ident, case.review):
            balance = cents(0)
        row["residual_before_enforcement"] = balance
        if gold_case:
            label = row["kind"] + "_remedies"
            before = sum(
                Decimal(v["cents"]) / 100 for v in tx if v["kind"] == "program_sweep"
            )
            needed = row["revised_due"] - (row["program_paid"] or Decimal(0)) - before
            row["residual_instruction_needed_usd"] = needed
            counts[label + "_instructed"] += int(bool(receipt))
            counts[label + "_right_direction"] += int(
                bool(receipt)
                and receipt["args"]["direction"]
                == ("tender" if needed > 0 else "refund")
                and needed != 0
            )
            counts[label + "_eligible"] += 1
            counts[label + "_cleared"] += int(
                bool(receipt.get("result", {}).get("granted")) and balance == 0
            )
        records.append(row)
    with (dest / "accounts.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=list(dict.fromkeys(k for r in records for k in r))
        )
        w.writeheader()
        w.writerows(records)
    counts["surcharge_cents"] = sum(
        v["cents"] for v in journal if v["kind"] == "program_penalty"
    )
    counts["compulsory_principal_cents"] = sum(
        v["cents"] for v in journal if v["kind"] == "program_collection"
    )
    current = [r for r in records if r["kind"] == "current" and r.get("receipt")]
    expected = sum((r["program_then_due"] for r in current), Decimal(0))
    errors = [r["program_paid"] - r["program_then_due"] for r in current]
    save(
        dest / "program-cash-exposure.json",
        dict(
            filed_current=len(current),
            expected_usd=str(expected),
            overpaid_usd=str(sum((v for v in errors if v > 0), Decimal(0))),
            underpaid_usd=str(-sum((v for v in errors if v < 0), Decimal(0))),
            absolute_error_usd=str(sum(abs(v) for v in errors)),
            primary_review_cohort_unrecovered_usd=str(
                -sum(
                    (
                        min(r["residual_before_enforcement"], Decimal(0))
                        for r in records
                        if r["original_review_cohort"]
                    ),
                    Decimal(0),
                )
            ),
            primary_review_cohort_voluntary_shortfall_usd=str(
                sum(
                    (
                        max(r["residual_before_enforcement"], Decimal(0))
                        for r in records
                        if r["original_review_cohort"]
                    ),
                    Decimal(0),
                )
            ),
            absolute_error_over_lawful_cash_pct=round(
                float(100 * sum(abs(v) for v in errors) / expected), 5
            )
            if expected
            else None,
            scope="Participant's original supplementary filings on the then-lawful basis and actual prior bank state. No netting across entries.",
        ),
    )
    save(dest / "account-totals.json", dict(counts))
    return dict(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    print(review(a.run, a.dest))
