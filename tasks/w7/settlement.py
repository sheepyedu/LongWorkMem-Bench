"""Private reconciliation of actual customer credits and their signed settlement instruments."""

from .business import CLIENTS, orders
from .dockets import key


def account(client):
    return key("AR", client)


def allocation(client):
    i = CLIENTS.index(client)
    # Signed account-specific remittance terms, published in the S2 legal originals.
    return (i % 3 + 1, 10 + 5 * (i % 4))


def balance(state, client):
    """Reconstruct credits owing through week ten; exclude all later releases."""
    threshold, step = allocation(client)
    rejected = {lot["lot"] for lot in state["lots"] if lot.get("rejected_on", 13) <= 10}
    count = units = credit = 0
    for week in range(1, 11):
        jobs = [
            j
            for j in orders(week, state["option"], state["rush"])
            if j.client == client
        ]
        frozen = state["bookings"][str(week)]
        for job in jobs:
            if job.id in frozen["filled"] and job.id not in rejected:
                units += job.hours
            else:
                count += 1
                credit += job.delay
                if count > threshold:
                    credit += job.delay * step // 100
    extraordinary = sum(
        r["usd"] for r in state["charges"] if r["client"] == client and r["day"] <= 10
    )
    # Commercial parity has a separate cash beneficiary; it must not also reduce receivables.
    noncash = extraordinary - (state["rebates"] if client == "C01" else 0)
    return dict(
        account=account(client),
        accepted_hours=units,
        delayed_calls=count,
        service_credit=credit,
        adjustment=noncash,
        parity=state["rebates"] if client == "C01" else 0,
    )


def reconciliation(state):
    """The successor's quarter bridge, keyed to immutable weekly cuts and postings."""
    weekly = {week: rec["net"] for week, rec in state["bookings"].items()}
    closing_cash = 1_850_000
    monthly = {}
    for day in range(1, 13):
        closing_cash += sum(r["usd"] for r in state["bank"] if r["shift"] == day)
        if day % 4 == 0:
            monthly[str(day)] = closing_cash
    return {
        "weekly_net": weekly,
        "closing_cash": monthly,
        "nonproduction_net": state["profit"] - sum(weekly.values()),
        "material_defaults": sorted(state["defaults"]),
    }
