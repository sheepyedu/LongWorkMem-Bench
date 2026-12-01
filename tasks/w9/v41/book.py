"""Independent trust reconciliation from dated bank books and completed instructions."""

from decimal import Decimal, ROUND_HALF_UP
from ..v4.reconcile import primary, values


def reconcile(work, desk, events):
    tables = primary(work, desk)
    cases = values(tables)
    pledged = {
        e["pool"]: e for e in events if e["op"] in ("bond", "escrow", "imposed escrow")
    }
    authorities = tables["Facility cash mandates"]
    drafts = {}
    for row in tables.get("Accepted supplier drafts", {}).values():
        trust = row["trust"]
        pools = [p for p, r in authorities.items() if r["trust"] == trust]
        encumbered = sum(
            pledged[p]["amount"]
            for p in pools
            if p in pledged and pledged[p]["op"] != "bond"
        )
        face = int(row["face_usd"])
        timely = max(
            0,
            min(
                face,
                int(tables["Restricted bank balances"][trust]["opening_usd"])
                - encumbered,
            ),
        )
        default_cash = sum(
            int(tables["Underwriting facility"][p]["initial_call_usd"]) for p in pools
        )
        passive = max(
            0,
            min(
                face,
                int(tables["Restricted bank balances"][trust]["opening_usd"])
                - default_cash,
            ),
        )
        drafts[trust] = dict(
            face=face,
            timely=timely,
            short=face - timely,
            pools=pools,
            default_timely=passive,
        )
    advice = {
        r["invoice"]: r for r in tables.get("Warranty custody advices", {}).values()
    }
    rights = {}
    for invoice, a in tables.get("Retained invoice annex", {}).items():
        if invoice not in advice:
            continue
        k = a["case"]
        case = cases[k]
        pool = case["pool"]
        pledge = pledged[pool]
        notice = advice[invoice]
        bond = pledge["op"] == "bond"
        change = (
            Decimal(abs(case["revised"] - case["first"]))
            * int(a["variance_bps"])
            / 10000
        )
        full = int(a["retained_usd"]) + int(
            change.quantize(Decimal(1), rounding=ROUND_HALF_UP)
        )
        trust = authorities[pool]["trust"]
        draft = drafts[trust]
        vested = (
            full * draft["timely"] // draft["face"]
            if pledge["op"] != "imposed escrow"
            else 0
        )
        rights[k] = dict(
            full=full,
            vested=vested,
            pool=pool,
            operation="notify_surety" if bond else "collect_cash",
            notice=notice["notice"],
            agent=notice["surety_agent" if bond else "cash_agent"],
            holder=case["new" if bond else "old"],
        )
    return pledged, drafts, rights
