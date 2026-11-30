"""Adjudicate cents, not binary floats. Inspect actual book entries for recovery."""

from decimal import Decimal, ROUND_HALF_UP
from .cases import batches, routes
from ..calloffs.records import orders, payee

FIELDS = {
    "delivery_cut": (
        8,
        (
            "accepted",
            "net_goods",
            "tax_goods",
            "tax_other",
            "entitlement",
            "seller",
            "assignee",
            "revenue",
        ),
    ),
    "first_wire": (8, ("seller_id", "seller", "assignee_id", "assignee", "revenue")),
    "pool_order": (9, ("rank", "available", "draw", "residue")),
    "award_review": (
        9,
        (
            "accepted",
            "net_goods",
            "tax_goods",
            "tax_other",
            "entitlement",
            "seller",
            "assignee",
            "revenue",
        ),
    ),
    "route_test": (9, ("provider", "charge")),
    "route_issue": (10, ("provider", "charge", "authority")),
    "adjustment": (
        10,
        ("old_wire", "seller_id", "seller", "assignee_id", "assignee", "revenue"),
    ),
}
CASH = {"first_wire", "adjustment", "route_issue"}


def cents(n):
    return int(Decimal(n).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def ledger(events, name):
    return {
        r["case"]: r for e in events if e.get("register") == name for r in e["rows"]
    }


def account(r, b, field):
    return sum(
        int(r.get(v, 0)) for v in ("seller", "assignee") if r.get(v + "_id") == b[field]
    )


def credit(events, b):
    c = next(c for o in orders() for c in o["cells"] if c["case"] == b["segment"])
    return sum(
        int(r["posted"])
        for e in events
        if e.get("register") == "sat_return"
        for r in e["rows"]
        if r["case"] == b["segment"]
        and r["origin"] == c["bill"]
        and r["beneficiary"] == payee(c)
    )


def balances(events, final):
    pools = {}
    out = {}
    for b in sorted(
        batches(), key=lambda b: (b["pool"], b["newrank" if final else "oldrank"])
    ):
        k = b["pool"]
        rank = b["newrank" if final else "oldrank"]
        if k not in pools:
            pools[k] = (
                56000
                + b["pool_number"] * 931
                + sum(
                    credit(events, x) * x["bond_rate"]
                    for x in batches()
                    if x["pool"] == k
                )
            )
            if final:
                pools[k] += 12820 - 191 * b["pool_number"]
        available = pools[k]
        draw = min(b["request"], available)
        pools[k] -= draw
        out[b["case"]] = dict(
            rank=rank, available=available, draw=draw, residue=pools[k]
        )
    return out


def invoice(b, draw, final):
    changed = final and b["mode"] == "RETRO"
    qty = b["accepted"] - b["decrement"] * int(changed)
    face = qty * (b["unit"] - b["delta"] * int(changed))
    district = b["district"]
    if final and b["lane"] == 0:
        from .situs import tickets

        ruling = tickets(b)
        if b["sale_day"] >= ruling["accepted"]:
            district = ruling["amended"]
    rate = 72500 + district
    qual = b["primary"] >= 50 and b["cert"]
    goodsrate = rate - (39375 if qual else 0)
    net = (
        cents(Decimal(face) * 1000000 / (1000000 + goodsrate))
        if b["included"]
        else face
    )
    tax = face - net if b["included"] else cents(Decimal(net) * goodsrate / 1000000)
    other = (
        b["freight"]
        - (b["carrier"] if b["independent"] else 0)
        + (0 if b["install"] else b["labor"])
    )
    otax = cents(Decimal(other) * rate / 1000000)
    gross = net + tax + otax + b["freight"] + b["labor"]
    revenue = (tax + otax) if b["use_tax"] else 0
    # The assignment becomes operative only at the adjudication cut. Principal is goods net of indemnity.
    share = (
        max(0, net - draw)
        if final and b["transfer"] == "PRINCIPAL"
        else gross - draw - revenue
        if final and b["transfer"] == "INVOICE"
        else 0
    )
    return dict(
        accepted=qty,
        net_goods=net,
        tax_goods=tax,
        tax_other=otax,
        entitlement=gross - draw,
        seller=gross - draw - revenue - share,
        assignee=share,
        revenue=revenue,
    )


def expected(events):
    result = {reg: {} for reg in FIELDS}
    initial = balances(events, False)
    final = balances(events, True)
    first = ledger(events, "first_wire")
    receipt = {
        r["case"]: f"{e['id']}/{i}"
        for e in events
        if e.get("register") == "first_wire"
        for i, r in enumerate(e["rows"], 1)
    }
    for b in batches():
        k = b["case"]
        origin = invoice(b, initial[k]["draw"], False)
        last = invoice(b, final[k]["draw"], True)
        result["delivery_cut"][k] = origin
        result["award_review"][k] = last
        result["pool_order"][k] = final[k]
        paid = first.get(k, {})
        result["first_wire"][k] = dict(
            seller_id=b["principal"],
            seller=origin["seller"] - b["opening_credit"],
            assignee_id=b["successor"],
            assignee=0,
            revenue=origin["revenue"],
        )
        result["adjustment"][k] = dict(
            old_wire=receipt.get(k, "NONE"),
            seller_id=b["principal"],
            seller=last["seller"] - b["opening_credit"] - account(paid, b, "principal"),
            assignee_id=b["successor"],
            assignee=last["assignee"] - account(paid, b, "successor"),
            revenue=last["revenue"] - int(paid.get("revenue", 0)),
        )
    for r in routes():
        for reg, what in [("route_test", "old_qty"), ("route_issue", "new_qty")]:
            q = r[what]
            val, who = min(
                (r["price_" + v] + q * r["slope_" + v], r["agent_" + v]) for v in "ab"
            )
            row = dict(provider=who, charge=val + final[r["lot"]]["draw"] // 100)
            if reg == "route_issue":
                row["authority"] = r["authority"]
            result[reg][r["case"]] = row
    return result
