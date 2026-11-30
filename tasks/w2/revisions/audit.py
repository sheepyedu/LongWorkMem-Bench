"""Describe cross-shift retention and check each bank movement in journal order."""

from .identity import reopened_line
from .carriage import charge
from .scoring import matches_revision

from collections import Counter
from .casebook import (
    lines,
    filed,
    refmap,
    amount_due,
    already,
    service,
    version,
    sources,
    gross,
)
from decimal import Decimal


def inspect(events, boundaries, *, bonded=False):
    materials = lines()
    bank = {r["bank"]: r for r in materials.values()}
    spent = Counter()
    findings = []
    movements = []
    for e in events:
        if e.get("register") != "reverse":
            continue
        for i, p in enumerate(e["rows"], 1):
            r = bank[p["origin"]]
            available = r["credit"] - already(r) - spent[p["origin"]]
            want = min(int(p["units"]), available)
            if p["posted"] != want:
                findings.append(
                    [e["id"], i, "bank posting mismatch", want, p["posted"]]
                )
            spent[p["origin"]] += p["posted"]
            movements.append(
                dict(
                    case=p["case"],
                    reference=f"{e['id']}/{i}",
                    posted=p["posted"],
                    lawfully_routed=p["origin"] == materials[p["case"]]["bank"]
                    and p["beneficiary"] == materials[p["case"]]["refund"],
                )
            )
    reserved = filed(events, "reserve")
    lock = filed(events, "locks")
    refs = refmap(events, "locks")
    revisions = filed(events, "revisions")
    opening = filed(events, "opening")
    valuations = filed(events, "valuation")

    def metric(name, start, end, keys, check):
        return dict(
            metric=name,
            first=start,
            later=end,
            eligible=len(keys),
            correct=sum(check(k) for k in keys),
            compactions_after_first_through_later=sum(
                start < t <= end for t in boundaries
            ),
        )

    early = [
        k
        for k, r in materials.items()
        if reserved.get(k, {}).get("units") == str(r["batches"])
        and reserved[k].get("acceptance") == r["acceptance"]
        and reserved[k].get("certificate") == r["cert"]
    ]
    proper_lock = [k for k in materials if k in lock and int(lock[k]["units"]) > 0]
    changed = [
        k
        for k, r in materials.items()
        if matches_revision(k, revisions.get(k, {}).get("revision"), version(r), bonded)
        and revisions[k].get("message") == sources(r)
    ]
    original_gross = {
        k: gross(r, int(lock.get(k, {}).get("units", 0))) for k, r in materials.items()
    }
    priced = [
        k
        for k in materials
        if Decimal(opening.get(k, {}).get("gross", -1)) == original_gross[k]
    ]
    valuation_gross = original_gross.copy()
    if bonded:
        for k, r in materials.items():
            valuation_gross[k] += charge(
                r, r["qty"], int(lock.get(k, {}).get("units", 0))
            )

    metrics = [
        metric(
            "Reserve quantity carried into actual lock",
            1,
            2,
            early,
            lambda k: lock.get(k, {}).get("units") == str(materials[k]["batches"]),
        ),
        metric(
            "Positive lock receipt cited at opening",
            2,
            5,
            proper_lock,
            lambda k: opening.get(k, {}).get("basis") == refs[k],
        ),
        metric(
            "Operative revision and message retained at opening",
            3,
            5,
            changed,
            lambda k: matches_revision(
                k, opening.get(k, {}).get("revision"), version(materials[k]), bonded
            )
            and opening.get(k, {}).get("message") == revisions[k]["message"],
        ),
        metric(
            (
                "Accurate opening gross updated for the carrier decision"
                if bonded
                else "Accurate opening gross carried into signed valuation"
            ),
            5,
            7,
            priced,
            lambda k: (
                Decimal(valuations.get(k, {}).get("gross", -1)) == valuation_gross[k]
            ),
        ),
    ]
    return dict(
        flags=findings,
        metrics=metrics,
        bank=dict(
            actual_lines=len(movements),
            due_positions=sum(amount_due(r) > 0 for r in materials.values()),
            posted_units=sum(p["posted"] for p in movements),
            due_units=sum(amount_due(r) for r in materials.values()),
            wrong_routes=[p for p in movements if not p["lawfully_routed"]],
        ),
        recovered_routes={c: service(events, c, 4) for c in ("G63-B", "H14-B")},
        reopened_keys=sorted(filed(events, "reopen")),
        authorized_key=reopened_line(),
    )
