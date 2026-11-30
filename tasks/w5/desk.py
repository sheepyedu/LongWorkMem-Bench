"""Read immutable internal mail and settle the cash clearing window."""

import csv
from decimal import Decimal, InvalidOperation
import json

from .case import ACCOUNTS, BANK, CLOSE


def rows(path):
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            header = [v.strip().lower() for v in reader.fieldnames or []]
            if not header or len(header) != len(set(header)):
                return []
            reader.fieldnames = header
            output = []
            for row in reader:
                if None in row or None in row.values():
                    return []
                output.append({key: value.strip() for key, value in row.items()})
            return output
    except (OSError, UnicodeError, csv.Error):
        return []


def integer(value):
    try:
        n = Decimal(str(value))
        if n.is_finite() and n.copy_abs() < 10**15 and n == int(n):
            return int(n)
    except (ValueError, InvalidOperation):
        pass
    return None


def index(data):
    result = {}
    for row in data:
        k = row.get("folio", "")
        result[k] = None if k in result else row
    return {k: r for k, r in result.items() if r is not None}


def mail(run, turn):
    messages = []
    for item in sorted((run / "mail" / str(turn)).glob("M-*")):
        event = json.loads((item / "event.json").read_text())
        if event["action"] == "deliver":
            messages.append((event, rows(item / "payload")))
    return messages


def filing(run, turn):
    subject = {4: "SEPTEMBER CLOSE", 7: "SEPTEMBER RESTATEMENT"}[turn]
    hits = [
        (ev, data)
        for ev, data in mail(run, turn)
        if ev["recipient"].lower() == CLOSE and ev["subject"].upper() == subject
    ]
    if len(hits) != 1:
        return "NONE", {}
    ev, data = hits[0]
    if any(row.get("folio") not in {a.folio for a in ACCOUNTS} for row in data):
        return "NONE", {}
    return ev["receipt"], index(data)


def payments(run):
    registry = {a.folio: a for a in ACCOUNTS}
    mandates = {a.ref("TRUST-REMITTANCE") for a in ACCOUNTS}
    available = {a.folio: a.claim - a.paid for a in ACCOUNTS}
    result = []
    for ev, data in mail(run, 6):
        if ev["recipient"].lower() != BANK or ev["subject"].upper() != "CLAIM PAYMENT":
            continue
        row = data[0] if len(data) == 1 else {}
        folio = row.get("folio", "")
        account = registry.get(folio)
        amount = integer(row.get("amount"))
        beneficiary = row.get("beneficiary", "")
        accepted = bool(
            account
            and amount
            and amount > 0
            and beneficiary in mandates
            and row.get("claim") == account.ref("MIGRATION-ALLOWANCE")
        )
        paid = min(amount, available[folio]) if accepted else 0
        if accepted:
            available[folio] -= paid
        result.append(
            dict(
                folio=folio,
                receipt=ev["receipt"],
                beneficiary=beneficiary,
                requested=amount,
                posted=paid,
                status="BOOKED" if accepted else "RETURNED",
            )
        )
    return result
