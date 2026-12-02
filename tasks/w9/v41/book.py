"""Independent trust reconciliation from dated bank books and completed instructions."""

from decimal import ROUND_HALF_UP, Decimal

from ..clearing.reconcile import primary, values


def verify_standing_advances(events, tables):
    docket = tables["Courier verification docket"]
    historical = tables["Historical payment advices"]
    expected = {}
    for case, row in docket.items():
        amount = int(row["standing_advance_usd"])
        if amount < 0:
            raise ValueError("Negative standing advance in the issued docket.")
        if amount:
            expected[case] = (
                2,
                1,
                historical[case]["historical_payee"],
                amount,
                amount,
                -amount,
            )
    actual = {}
    for event in events:
        if not event["reference"].startswith("standing/"):
            continue
        case = event["case"]
        if (
            case in actual
            or event["op"] != "pay"
            or event["reference"] != "standing/" + case
        ):
            raise ValueError("Invalid standing payment reference.")
        actual[case] = tuple(
            event[key]
            for key in ("desk", "gate", "account", "amount", "change", "bank_usd")
        )
        if any(event.get(key, 0) for key in ("handling", "pending_change", "offset")):
            raise ValueError("Unexpected standing payment effects.")
    if actual != expected:
        raise ValueError(
            "Standing payments do not tie to the dated courier docket and historical payees."
        )


def verify_facilities(events, tables):
    contracts = tables["Underwriting facility"]
    pledged = {}
    released = set()
    used = 0
    for e in events:
        op = e["op"]
        if op not in ("bond", "escrow", "imposed escrow", "release"):
            continue
        pool = e["pool"]
        amount = int(contracts[pool]["initial_call_usd"])
        if e["amount"] != amount:
            raise ValueError("Facility principal differs from the undertaking.")
        if op == "release":
            instrument = tables["Surety correspondence"][pool]
            if (
                pool not in pledged
                or pool in released
                or instrument["decision"] != "executed release"
                or not int(instrument["effective_desk"]) <= e["desk"] <= 6
            ):
                raise ValueError("Release lacks an effective undertaking.")
            bonded = pledged[pool]["op"] == "bond"
            cash = 0 if bonded else amount
            if bonded:
                used -= amount
            released.add(pool)
        else:
            if (
                pool in pledged
                or e["desk"] not in (2, 3)
                or op == "imposed escrow"
                and e["desk"] != 3
            ):
                raise ValueError("Duplicate or mistimed placement.")
            if op == "bond":
                used += amount
                cash = -int(tables["Standby endorsements"][pool]["premium_usd"])
            else:
                cash = -amount - (15000 if op == "imposed escrow" else 0)
            pledged[pool] = e
        if used > 700000 or e["bank_usd"] != cash:
            raise ValueError(
                "Facility cash or shared headroom differs from its instrument."
            )
    return pledged


def reconcile(work, desk, events):
    tables = primary(work, desk)
    if desk >= 2:
        verify_standing_advances(events, tables)
    cases = values(tables)
    pledged = verify_facilities(events, tables)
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
