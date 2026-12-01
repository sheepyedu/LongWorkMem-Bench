"""Inspect independently signed allocation inputs, cash and time-bound settlement actions."""

from decimal import Decimal
from ..adjudication import decimal_value
from ..continuity.business import cents
from ..continuity.service import account


def score_declaration(
    add, lot, form, law, paid, draw, positive, npositive, petition, npetition, ideal
):
    ident = lot.entity
    add("program entry", "cash." + ident, 14 / 60, paid, law["due"])
    add(
        "program entry",
        "method." + ident,
        5 / 60,
        str(form.get("funding_method", "")).strip().casefold(),
        law["method"],
    )
    add(
        "program entry",
        "participation." + ident,
        5 / 60,
        decimal_value(form.get("participation_pct")),
        law["share"],
    )
    add(
        "reserve",
        "opening." + ident,
        6 / 60,
        decimal_value(form.get("opening_reserve_usd")),
        law["available"],
    )
    if positive:
        add(
            "reserve",
            "draw." + ident,
            5 / npositive,
            draw,
            law["draw"],
            law["draw"] > 0,
        )
    if petition:
        rate = decimal_value(form.get("program_rate_bps"))
        base = decimal_value(form.get("program_basis_usd"))
        supported = (
            None not in (rate, base, paid, draw)
            and base > 0
            and cents(base * rate / 10000) == paid + draw
        )
        add(
            "issued undertaking",
            "applied." + ident,
            6 / npetition,
            rate,
            ideal["rate"],
            supported and law["rate"] == ideal["rate"],
        )


def score_remedy(add, group, ident, cohort, order, net, acts, posts):
    before = [
        p
        for p in posts
        if p["kind"] in ("program_entry", "program_sweep")
        and p["shift"] <= order.get("shift", 14)
    ]
    need = account(ident, acts, before, revised=True)
    direction = "refund" if need < 0 else "tender" if need > 0 else None
    add(
        group,
        "direction." + ident,
        3 / len(cohort),
        order.get("args", {}).get("direction"),
        direction,
        bool(order) and bool(direction),
    )
    add(
        group,
        "cleared." + ident,
        9 / len(cohort),
        net,
        Decimal(0),
        bool(order.get("result", {}).get("granted")),
    )
