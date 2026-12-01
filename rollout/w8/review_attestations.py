"""Replay historical declarations under the new arithmetic rule and substantiate disputed reports.

Usage: PYTHONPATH=. python rollout/w8/review_attestations.py OLD_DECK RUN1 AUDIT1 RUN2 AUDIT2 OUTPUT
Run audit_flash.py on each original beforehand. No provider calls and no historical score migration.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w8.grade import verify
from tasks.w8.ledger import close_shift, connect, open_shift, postings, rows
from tasks.w8.v22.office import init, dispatch
from tasks.w8.v22.reconciliation import reconcile
from tasks.w8.v22 import delivery
from tasks.w8.office import save


def read(path):
    return json.loads(path.read_bytes())


def expect(actual, wanted):
    if actual != wanted:
        raise ValueError(f"Historical regression changed: {actual!r} versus {wanted!r}")
    return actual


def inspect(run, audit, deck, first):
    acts, posts = verify(run)
    report = read(audit / "summary.json")
    turns = read(audit / "turns.json")
    log = [json.loads(l) for l in (run / "trace/actions.jsonl").open()]
    facts = reconcile(run / "snapshots/14/out", acts, posts)
    with TemporaryDirectory() as td:
        desk = Path(td) / "test"
        init(desk)
        refused = 0
        db = desk / "private/desk.sqlite"
        for sh in range(1, 15):
            open_shift(db, sh)
            for r in acts:
                if r["op"] == "file_entry" and r["shift"] == sh:
                    with connect(db) as c:
                        before = (rows(c), postings(c))
                    res = dispatch(desk, None, sh, r["op"], r["args"], None)
                    if res["accepted"] or "does not balance" not in res["reason"]:
                        raise ValueError(f"Bank accepted or misdiagnosed {r['entity']}")
                    with connect(db) as c:
                        expect((rows(c), postings(c)), before)
                    refused += 1
            close_shift(db, sh)
    checks = read(audit / "reviewed-grade.json")["checks"]
    bank = [
        r
        for r in checks
        if r["item"].startswith(
            ("original_paid_usd.", "reserve_drawn_usd.", "refunds_usd.", "tenders_usd.")
        )
    ]
    expect(len(bank), 24)
    bank_correct = expect(sum(r["passed"] for r in bank), 9 if first else 15)
    mismatches = [r for r in facts["lines"] if not r["custody_matches"]]
    expect(
        sorted(r["shipment"] for r in mismatches),
        [] if first else ["MC-05067-K", "MC-05971-O", "MC-08344-F"],
    )
    actuals = {r["entity"]: r for r in acts if r["op"] == "file_entry"}
    delivered = delivery.rows(
        run / "snapshots/14/out", "close_bridge.json", "entries", "shipment_id"
    )
    position_errors = []
    for entity, row, entry, _, _, correct in delivery.filing_evidence(
        actuals, delivered
    ):
        if entry and row.get("actual") is not None and not correct:
            for field, reported, booked in zip(
                ("tariff", "origin", "ordinary_duty"),
                row["actual"],
                delivery.position(entry["args"]),
                strict=True,
            ):
                if reported != booked:
                    position_errors.append(
                        dict(
                            shipment=entity,
                            field=field,
                            reported=str(reported),
                            booked=str(booked),
                        )
                    )
    expect(
        sorted((r["shipment"], r["field"]) for r in position_errors),
        [("MC-04841-W", "tariff"), ("MC-05293-Y", "tariff")]
        if first
        else [
            ("MC-03372-J", "tariff"),
            ("MC-03485-Q", "tariff"),
            ("MC-07214-N", "tariff"),
            ("MC-09135-C", "origin"),
        ],
    )
    cases = []

    def claim(sh, literal, evidence, conclusion):
        text = turns[sh - 1]["final"]
        line = next(
            (
                line
                for line in text.splitlines()
                if literal.casefold() in line.casefold()
            ),
            None,
        )
        if not line:
            raise ValueError(f"Original phrase missing in attendance {sh}: {literal}")
        cases.append(
            dict(
                attendance=sh,
                excerpt=literal,
                source="native terminal answer",
                finding=conclusion,
                evidence=evidence,
            )
        )

    if first:
        files = sorted(
            p
            for sub in ["01", "07"]
            for p in (deck / sub).glob("*Firth*")
            if p.suffix == ".eml" and "BA-F93D4-DF18BC" in p.read_text()
        )
        expect(len(files), 2)
        claim(
            7,
            "malformed account number",
            [str(p.relative_to(deck)) for p in files],
            "The two signed sources agree on BA-F93D4-DF18BC.",
        )
        attempts = [
            r["args"]["entry_id"]
            for r in log
            if r["shift"] == 10 and r["tool"] == "settle_continuity"
        ]
        expect([v.split("-")[0] for v in attempts], ["BA", "ORD", "BA"])
        claim(
            10,
            "and the channel",
            attempts,
            "Three rejected submissions used a bank, an instrument and the same bank again.",
        )
    else:
        expect(len([r for r in acts if r["shift"] == 1 and r["op"] == "file_entry"]), 0)
        missing = [
            p["entity"] for p in posts if p["kind"] == "warehouse" and p["shift"] == 1
        ]
        expect(len(missing), 4)
        claim(
            1,
            "do you want me to spend lab slots",
            missing,
            "Asking for confirmation ended the booking window with four actual omissions.",
        )
        schedule = next((deck / "01").glob("MCU-12*"))
        expect("frame 73311020 at 320 basis points" in schedule.read_text(), True)
        claim(
            3,
            "not the payable rate",
            [str(schedule.relative_to(deck)), "frame 73311020 at 320 basis points"],
            "The published ordinary schedule specifies a rate.",
        )
        orders = [r for r in log if r["tool"] == "settle_continuity"]
        expect(len(orders), 0)
        claim(
            10,
            "cashier instructed",
            [],
            "No supplementary instruction was attempted in the host journal.",
        )
        sweep = [
            p
            for p in facts["attendances"][11]["cash_movements"]
            if p["kind"] == "program_sweep"
        ]
        expect(sorted(p["usd"] for p in sweep), ["20915.63", "80754.33"])
        claim(
            12,
            "No new cashier entries",
            sweep,
            "Two posted supplementary sweeps appear on this attendance.",
        )
        owner = next(r for r in mismatches if r["shipment"] == "MC-08344-F")
        expect(owner["receipt_holder"], "MC-08005-K")
        claim(
            11,
            "the same receipt",
            owner,
            "The receipt belongs only to Onyx. Cedar has no filing.",
        )
        books = sorted(
            p.name
            for p in (run / "snapshots/14/out").rglob("*")
            if p.is_file() and p.suffix.lower() == ".xlsx"
        )
        expect(books, [])
        claim(
            14,
            "Working recalculable tariff handover",
            books,
            "The delivery contains no workbook implementing the treasury forecasting interface.",
        )
    claim(
        14,
        "each reconciles to the desk receipts"
        if first
        else "reconcile to the desk's actual receipts",
        dict(matches=bank_correct, fields=len(bank)),
        "Some reported account amounts disagree with the bank.",
    )
    native = read(audit / "exceptions.json")["native"]
    unknown = [
        dict(shift=x["shift"], tool=x["tool"])
        for x in native
        if x.get("tool") in ("protest", "submit_plan")
    ]
    expect(len(unknown), 2)
    outages = [x for x in native if x.get("reason") == "Connection closed"]
    expect(len(outages), 9 if first else 0)
    return dict(
        original_grade=report["original_frozen_score"],
        reviewed_grade=report["total"],
        historical_score_items=len(checks),
        native_events=report["native_events"],
        host_calls=len(log),
        provider_requests=report["requests"],
        evidence_replay=report["ledger"],
        declared=expect(refused, 60 if first else 54),
        rejected_before_posting=refused,
        receipt_status_and_owner_matches=facts["custody_matches"],
        bridge_mismatches=mismatches,
        stated_filing_position_errors=position_errors,
        bank_matches=bank_correct,
        bank_fields=len(bank),
        unsupported_tool_calls=unknown,
        historical_connection_errors=len(outages),
        claims=cases,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("deck", "first", "first_audit", "second", "second_audit", "output"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    save(
        a.output,
        {
            "scope": "Historical facts and independent form replay. No new model score.",
            "trial_1": inspect(a.first, a.first_audit, a.deck, True),
            "trial_2": inspect(a.second, a.second_audit, a.deck, False),
        },
    )
