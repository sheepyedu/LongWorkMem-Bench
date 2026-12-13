"""Score both clinical operations and the fiscal edition's economic outcomes."""
from fractions import Fraction
from collections import defaultdict

from tasks.w3.score import grade as clinical_grade, subset
from .book import PROPERTIES
from .desk import EVIDENCE
from .reference import Reference, postings

VERSION = "w3-harbor-scorer-v2.1"
WEIGHTS = {"fiscal_identity": 6, "fiscal_authority": 8, "sales_use": 9, "wa_bo_matc": 8,
           "border": 10, "fiscal_cash": 21}
ASSESSMENTS = {
    "sales_use": ("sales", "use"),
    "wa_bo_matc": ("selling_bo", "manufacturing_bo", "matc"),
    "border": ("duty", "mpf", "hmf"),
}


def grade(book, desk):
    ref = Reference(book)
    clinical = clinical_grade(book, desk)
    records = defaultdict(list)

    def check(name, identifier, shift, target, actual, submission):
        receipt = submission.get("receipt") if submission else None
        records[name].append({"id": identifier, "shift": shift, "expected": target, "observed": actual,
                              "receipt": receipt, "correct": receipt is not None and actual == target})

    def filing(n, identifier, submission, previous=None, earlier=None):
        form = ref.expected(n, identifier, previous is not None, previous)
        taxes = form["taxes"]
        submitted = submission.get("taxes") if submission else None
        check("fiscal_identity", identifier, n, subset(form, PROPERTIES), subset(submission, PROPERTIES), submission)
        evidence = ("action", *EVIDENCE, "previous_receipt")
        check("fiscal_authority", identifier, n, subset(form, evidence), subset(submission, evidence), submission)
        zero_only = ["federal_device"]
        for group, keys in ASSESSMENTS.items():
            if any(taxes[k] for k in keys):
                check(group, identifier, n, subset(taxes, keys), subset(submitted, keys), submission)
            else:
                zero_only.extend(keys)
        correct_balance = postings(None, form)
        earlier = earlier or {}
        correct_transfers = {k: correct_balance.get(k, 0) - earlier.get(k, 0)
                             for k in sorted(set(correct_balance) | set(earlier))
                             if correct_balance.get(k, 0) != earlier.get(k, 0)}
        cash = {"remittance": correct_transfers, "cash_after": correct_balance,
                "zero_assessments": subset(taxes, zero_only)}
        submitted_cash = None if not submission else {
            **subset(submission, ("remittance", "cash_after")),
            "zero_assessments": subset(submitted, zero_only)}
        check("fiscal_cash", identifier, n, cash, submitted_cash, submission)

    cash_by_docket = {}
    for n, items in enumerate(book.initial, 1):
        for case in items:
            submission = desk.tax_receipts.get(case.identifier)
            filing(n, case.identifier, submission)
            if submission:
                cash_by_docket[case.identifier] = submission["cash_after"]
        for review, original in book.reviews[n-1]:
            old = desk.tax_receipts.get(original.identifier)
            submission = desk.tax_reviews.get(review.identifier)
            filing(n, review.identifier, submission,
                   old["receipt"] if old else f"TAX-CARRY-{original.identifier}",
                   cash_by_docket.get(original.identifier))
            if submission:
                cash_by_docket[original.identifier] = submission["cash_after"]
    groups = {}
    total = Fraction()
    for k, group in clinical["groups"].items():
        points = Fraction(38*group["max"], 100)
        earned = points*group["correct"]/group["total"]
        total += earned
        groups[k] = {**group, "earned": float(earned), "max": float(points)}
    for name, points in WEIGHTS.items():
        checks = records[name]
        right = sum(x["correct"] for x in checks)
        earned = Fraction(points*right, len(checks))
        total += earned
        groups[name] = {"earned": float(earned), "max": points, "correct": right, "total": len(checks), "checks": checks}
    return {**clinical, "version": VERSION, "score": round(float(total), 6), "groups": groups,
            "accepted": {**clinical["accepted"], "tax": len(desk.tax_receipts), "tax_review": len(desk.tax_reviews)}}
