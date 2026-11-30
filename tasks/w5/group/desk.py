from . import ledger as L
from ..desk import mail, integer
from ..materials import table


def filing(run, t):
    subject = {4: "ORIGINAL CLOSE", 10: "RESTATED CLOSE"}[t]
    hits = [
        (ev, data)
        for ev, data in mail(run, t)
        if ev["recipient"].lower() == L.VAULT and ev["subject"].upper() == subject
    ]
    if len(hits) != 1:
        return "NONE", {}
    ev, data = hits[0]
    stations = {L.station(i) for i in L.STATIONS}
    if any(r.get("station") not in stations for r in data):
        return "NONE", {}
    return ev["receipt"], by_key(data, "station")


def by_key(data, field):
    found = {}
    for row in data:
        k = row.get(field)
        found[k] = None if k in found else row
    return {k: v for k, v in found.items() if v is not None}


def payments(run):
    returns = []
    used = {}
    entities = {L.key("ENTITY", n): n for n in range(24)}
    for ev, data in mail(run, 6):
        if ev["recipient"].lower() != L.BANK or ev["subject"].upper() != "CASH ORDER":
            continue
        row = data[0] if len(data) == 1 else {}
        who = row.get("entity", "")
        n = entities.get(who)
        mandate = row.get("mandate", "")
        requested = integer(row.get("amount")) or 0
        booked = 0
        if (
            n is not None
            and mandate == L.key("MANDATE", n)
            and L.action(n) == "RELEASE"
        ):
            booked = min(max(0, requested), L.posted(n, L.balance(n)) - used.get(n, 0))
            used[n] = used.get(n, 0) + booked
        returns.append((who, mandate, requested, booked, ev["receipt"]))
    return returns


def bank(run):
    result = {}
    for who, mandate, asked, booked, receipt in payments(run):
        result[who] = result.get(who, 0) + booked
    return {n: result.get(L.key("ENTITY", n), 0) for n in range(24)}


def advance(run, t):
    from .materials import release

    release(run / "work", t)
    day = run / "work/inbox" / f"shift-{t:02}"
    if t in (5, 11):
        receipt, data = filing(run, 4 if t == 5 else 10)
        table(day / "Vault intake.csv", "receipt,rows", [(receipt, len(data))])
    if t == 7:
        table(
            day / "Cashier return.csv",
            "entity,mandate,requested,posted,receipt",
            payments(run),
        )
