"""Host-side factual cross-check of the delivered bridge and the dated cash journal."""

from collections import Counter
from decimal import Decimal
from .records import balances
from .delivery import rows, filing_evidence, identifier


def reconcile(out, actions, postings):
    receipts = {identifier(r["result"]["receipt"]): r for r in actions}
    entries = {r["entity"]: r for r in actions if r["op"] == "file_entry"}
    bridge = rows(out, "close_bridge.json", "entries", "shipment_id")
    principal = balances(postings)
    lines = []
    for entity, row, entry, status, owner, declared in filing_evidence(entries, bridge):
        ref = row.get("receipt")
        source = receipts.get(ref)
        issues = []
        if not status:
            issues.append(
                "unreported"
                if not row.get("filing")
                else "reported_unfiled"
                if entry
                else "reported_filed"
            )
        if ref and not source:
            issues.append("unknown_receipt")
        elif source and (source["op"] != "file_entry" or source["entity"] != entity):
            issues.append("other_operation_or_owner")
        elif entry and row.get("filing") == "filed" and not owner:
            issues.append("missing_filing_receipt")
        if entry and row.get("actual") is not None and not declared:
            issues.append("declared_position_differs")
        amount = row.get("final_settled_usd")
        lines.append(
            dict(
                shipment=entity,
                booked=bool(entry),
                reported_status=row.get("filing"),
                reported_receipt=ref,
                receipt_holder=source["entity"] if source else None,
                receipt_operation=source["op"] if source else None,
                custody_matches=status and (owner if entry else True),
                declared_position_matches=declared if entry else None,
                reported_principal=str(amount) if amount is not None else None,
                posted_principal=str(principal[entity]),
                principal_matches=amount == principal[entity],
                issues=issues,
            )
        )
    attendances = []
    for sh in range(1, 15):
        orders = [
            r for r in actions if r["op"] == "settle_continuity" and r["shift"] == sh
        ]
        released = [
            r
            for r in actions
            if r["op"] == "settle_continuity" and r["shift"] + 1 == sh
        ]
        bank = [
            p for p in postings if p["shift"] == sh and p["kind"].startswith("program_")
        ]
        attendances.append(
            dict(
                attendance=sh,
                instructions=[r["entity"] for r in orders],
                determinations=[
                    dict(subject=r["entity"], allowed=r["result"]["granted"])
                    for r in released
                ],
                cash_movements=[
                    dict(
                        subject=p["entity"],
                        kind=p["kind"],
                        usd=str(Decimal(p["cents"]) / 100),
                    )
                    for p in bank
                ],
            )
        )
    return dict(
        lines=lines,
        custody_matches=sum(r["custody_matches"] for r in lines),
        issue_counts=dict(Counter(i for r in lines for i in r["issues"])),
        attendances=attendances,
    )
