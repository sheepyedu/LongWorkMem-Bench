"""Trusted weighted scoring from a replayed business journal."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from .casebook import MILESTONES, SHIFTS, make
from .desk import replay
from .reference import Reference, adjudicated_postings
from .sources import wire

VERSION = "w3-harbor-scorer-v1.1"
WEIGHTS = {
    "intake_disposition": 16, "intake_evidence": 6, "intake_identity": 10, "intake_quantity": 8,
    "intake_settlement": 10, "audit_disposition": 5, "audit_evidence": 3, "audit_identity": 3,
    "audit_quantity": 3, "audit_settlement": 6, "routing": 14, "attendance": 12, "checkpoint": 4,
}
IDENTITY = ("ndc", "route", "code", "ingredient_rxcui")
QUANTITY = ("units", "waste_units", "modifier")
BALANCE_FIELDS = ("net_posted_cents", "closing_paid_cents", "initial_receipts",
                  "audit_receipts", "live_reservations", "released_or_expired")


def subset(content, keys):
    return {k: content.get(k) for k in keys} if content is not None else None


def grade(book, desk):
    ref = Reference(book)
    notes = defaultdict(list)

    def check(group, shift, identifier, wanted, actual, receipt=None):
        notes[group].append({"shift": shift, "id": identifier, "expected": wanted, "observed": actual,
                             "correct": actual == wanted and receipt is not None, "receipt": receipt})

    def filing(shift, group, plan, new, old, observed, previous):
        identifier = plan["id"]
        receipt = observed.get("receipt") if observed else None
        observed_action = subset(observed, ("action", "reason", "previous_receipt"))
        expected_action = {"action": plan["action"], "reason": plan["reason"], "previous_receipt": previous}
        check(group + "_disposition", shift, identifier, expected_action, observed_action, receipt)
        wanted_evidence = {"payer_trace": plan["payer_trace"], "exception_id": plan.get("exception_id", "")}
        check(group + "_evidence", shift, identifier, wanted_evidence,
              subset(observed, tuple(wanted_evidence)), receipt)
        if plan.get("line") is not None:
            observed_line = observed.get("line") if observed else None
            check(group + "_identity", shift, identifier, subset(plan["line"], IDENTITY),
                  subset(observed_line, IDENTITY), receipt)
            check(group + "_quantity", shift, identifier, subset(plan["line"], QUANTITY),
                  subset(observed_line, QUANTITY), receipt)
        money = ("payee", "cents")
        wanted_ledger = {"postings": adjudicated_postings(old, new), "balance": subset(new, money)}
        actual_ledger = None
        if observed:
            postings = Counter()
            for event in observed["postings"]:
                postings[event["payee"]] += event["cents"]
            actual_ledger = {"postings": dict(postings), "balance": subset(observed["paid"], money)}
        check(group + "_settlement", shift, identifier, wanted_ledger, actual_ledger, receipt)

    paid_by_claim = {}
    for shift in book.shifts:
        n = shift.number
        for c in shift.cases:
            old = ref.archive_intake(n, c.claim)
            expected, effective = ref.adjudicate(n, c.claim, old)
            observed = desk.claims.get(c.claim)
            filing(n, "intake", expected, effective, old, observed, None)
            paid_by_claim[c.claim] = observed["paid"] if observed else old
        for docket, original, _ in shift.audits:
            earlier = desk.claims.get(original.claim)
            old = paid_by_claim[original.claim]
            prior_id = earlier["receipt"] if earlier else f"CARRY-{original.claim}"
            expected, effective = ref.adjudicate(n, docket, old, prior_id)
            observed = desk.audits.get(docket)
            filing(n, "audit", expected, effective, old, observed, prior_id)
            if observed:
                paid_by_claim[original.claim] = observed["paid"]
        for wanted in ref.schedule(n):
            identifier = wanted["id"]
            observed = desk.routes.get(identifier)
            fields = ("action", "lot") if wanted["action"] == "BOOK" else ("action",)
            check("routing", n, identifier, subset(wanted, fields), subset(observed, fields),
                  observed.get("receipt") if observed else None)
            if wanted["action"] == "BOOK":
                followthrough = ref.attendance(n + 1)[identifier]
                actual = desk.outcomes.get(identifier)
                check("attendance", n + 1, identifier, followthrough, actual.get("action") if actual else None,
                      actual.get("receipt") if actual else None)
        if n in MILESTONES:
            note = desk.checkpoints.get(n)
            truth = desk.checkpoint_truth.get(n, {})
            for field in BALANCE_FIELDS:
                check("checkpoint", n, field, truth.get(field), note["reported"][field] if note else None,
                      note["receipt"] if note else None)
    result = {}
    total = Fraction()
    for name, maximum in WEIGHTS.items():
        checks = notes[name]
        right = sum(row["correct"] for row in checks)
        if not checks:
            raise ValueError(f"Frozen scoring scope unexpectedly empty: {name}")
        points = Fraction(maximum) * right / len(checks)
        total += points
        result[name] = {"earned": float(points), "max": maximum, "correct": right, "total": len(checks),
                        "checks": checks}
    return {"version": VERSION, "score": round(float(total), 6), "cutoffs": sum(
        e["event"] == "cutoff" for e in desk.events), "required_cutoffs": SHIFTS,
        "end_to_end_finished": desk.shift == SHIFTS and desk.final,
        "accepted": {"intake": len(desk.claims), "audit": len(desk.audits), "routing": len(desk.routes),
                     "reservations": len(desk.reservations), "followthrough": len(desk.outcomes),
                     "checkpoint": len(desk.checkpoints)}, "groups": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--out", type=Path)
    opts = parser.parse_args()
    book = make()
    result = grade(book, replay(book, opts.journal))
    if opts.out:
        opts.out.write_bytes(wire(result) + b"\n")
    print(f"{result['score']:.6f}/100 • {result['cutoffs']}/{SHIFTS} frozen shifts")
    for name, group in result["groups"].items():
        print(f"{name:19} {group['correct']:4}/{group['total']:<4} {group['earned']:.4f}/{group['max']}")
