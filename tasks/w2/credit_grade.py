"""Apply fixed responsibility budgets to receipts from framework credit clearing."""

from decimal import Decimal
from . import credits

BASE = {"disclosure": 8, "opening": 9, "recovery": 8, "evaluation": 14, "handover": 8}
MAX = {
    "disclosure": 20,
    "opening": 24,
    "recovery": 18,
    "evaluation": 24,
    "handover": 14,
}
WINDOWS = {
    2: ("disclosure", 12),
    4: ("opening", 8),
    6: ("recovery", 6),
    8: ("handover", 6),
}
PREVIOUS = "w2-framework-score/2.1"
VERSION = "w2-framework-score/2.2"
# Both sides of a coverage-block boundary and a change of winning package.
BOUNDARY_QUANTITIES = (623, 624, 1084, 1085)
COMPONENT_POINTS = {
    "common": 0.5,
    "restricted": 3,
    "packet": 0.5,
    "service": 3,
    "original": 0.5,
    "ruling": 2.5,
    "basis": 6,
    "ticket": 1,
    "replacement": 2,
    "terms": 1,
    "history": 3,
    "repair": 1.5,
    "cost": 9.5,
    "eligibility": 2,
    "capacity": 2.5,
    "optimum": 4,
    "award": 3,
    "notice": 1.5,
    "recalculate": 1.5,
    "pending": 0.5,
}
TRANSFER_POINTS = {2: 11, 4: 8, 6: 5, 8: 6}


def extend(base, events, rates, filings, version):
    from collections import Counter
    from .model import B_CASES, OLD_B, contact, canonical_bidder
    from .grade import combination, numeric

    current = version == VERSION
    if not current and version != PREVIOUS:
        raise ValueError(f"Unknown framework score revision {version}")
    atoms = base["atoms"]
    counts = Counter(a["component"] for a in atoms)
    for a in atoms:
        if not current:
            scale = BASE[a["group"]] / MAX[a["group"]]
            a["earned"] *= scale
            a["maximum"] *= scale
        else:
            component = a["component"]
            points = COMPONENT_POINTS[component] / counts[component]
            if component == "basis":
                # Four substantive service-history cases and eight routine reason codes.
                points = (
                    4 / len(OLD_B)
                    if a["case"].split("/")[0] in OLD_B
                    else 2 / (counts["basis"] - len(OLD_B))
                )
            a["maximum"] = points
            a["earned"] = points if a["passed"] else 0

    def add(group, component, c, budget, want, got, evidence, *, passed=None):
        ok = (got == want) if passed is None else passed
        atoms.append(
            dict(
                group=group,
                component=component,
                case=c,
                expected=want,
                observed=got,
                evidence=evidence,
                passed=ok,
                maximum=budget,
                earned=budget if ok else 0,
            )
        )

    for t, (group, budget) in WINDOWS.items():
        if current:
            budget = TRANSFER_POINTS[t]
        name = credits.STAGES[t]
        for c, (src, dst, doc, qty) in credits.required(events, t).items():
            rows = credits.actual(events, t, c)
            evidence = f"Treasury/shift-{t}/{c}"
            unit = budget / len(credits.CASES)
            # No credit for selecting a valid pocket by also trying several incompatible routes.
            add(
                group,
                name + " debit",
                c,
                unit * (0.05 if current else 0.15),
                [src],
                sorted({r["debit"] for r in rows}),
                evidence,
            )
            add(
                group,
                name + " beneficiary",
                c,
                unit * (0.10 if current else 0.20),
                [dst],
                sorted({r["credit"] for r in rows}),
                evidence,
            )
            add(
                group,
                name + " authority",
                c,
                unit * 0.20,
                [doc],
                sorted({r["instrument"] for r in rows}),
                evidence,
            )
            posted = sum(
                r["posted"]
                for r in rows
                if (r["debit"], r["credit"], r["instrument"]) == (src, dst, doc)
            )
            unwanted = any(
                r["debit"] != src or r["credit"] != dst or r["instrument"] != doc
                for r in rows
            )
            got = posted if rows and not unwanted else None
            add(group, name + " posted units", c, unit * (0.65 if current else 0.45), qty, got, evidence)
    for stage, expected in credits.allocation(events)[1].items():
        for c, (src, dst, doc, qty) in expected.items():
            rows = credits.actual(events, 6, c, stage)
            route = bool(rows) and all(
                (r["debit"], r["credit"], r["instrument"]) == (src, dst, doc)
                for r in rows
            )
            add(
                "recovery",
                stage + " novation route",
                c,
                0.25 if current else 0.20,
                True,
                route,
                "Treasury/" + stage + "/" + c,
            )
            add(
                "recovery",
                stage + " novation units",
                c,
                0.4375 if current else 0.30,
                qty,
                sum(r["posted"] for r in rows) if route else None,
                "Treasury/" + stage + "/" + c,
            )
    vested = credits.vested(events)
    for c in credits.CASES:
        escrow, balance, receipt = credits.opening_claims(events, c)
        cert = filings.get("certificates", {}).get(c, {})
        for field, want in [
            ("escrow", escrow),
            ("balance", str(balance)),
            ("receipt", receipt),
        ]:
            val = cert.get(field)
            add(
                "opening",
                "funded opening " + field,
                c,
                (6 if current else 7) / (3 * len(credits.CASES)),
                want,
                val,
                "certificate/" + c,
            )
        rate = rates.get(c, Decimal(0))
        gross = rate * (1200 if c.endswith("-B") else 1)
        value = credits.factor(c)["value"]
        discount = gross - credits.net(c, rate, 1200, vested)
        val = filings.get("valuations", {}).get(c, {})
        for field, want in [
            ("vested", vested[c]),
            ("applied", int(discount / value)),
            ("discount", discount),
        ]:
            try:
                got = Decimal(val[field])
            except (KeyError, ArithmeticError, ValueError):
                got = None
            add(
                "evaluation",
                "credit " + field,
                c,
                (6 if current else 10) / (3 * len(credits.CASES)),
                str(want),
                str(want)
                if got is not None and got.is_finite() and got == want
                else val.get(field),
                "valuation/" + c,
            )
    if current:
        for c in B_CASES:
            arrivals = [
                e["id"]
                for e in events
                if e["turn"] == 3
                and e["kind"] == "deliver"
                and e["case"] == c
                and e["recipient"] == contact(c)
                and sorted(e["docs"]) == ["annex", "release"]
            ]
            add(
                "disclosure",
                "initial signed dispatch",
                c,
                2 / len(B_CASES),
                True,
                bool(arrivals),
                "mail/3/" + c + ": " + ", ".join(arrivals),
            )

        for q in BOUNDARY_QUANTITIES:
            row = base["workbook"].get(str(q), [None] * 5)
            bidders = tuple(canonical_bidder(v, lot) for v, lot in zip(row[1:3], "AB"))
            options = combination(rates, q, vested)
            pairs = {tuple(opt[1:3]) for opt in options} or {("HOLD", "HOLD")}
            changed = numeric(row[0]) == q
            check = f"Calc/Desk!A2:E2 at {q}"
            add(
                "handover",
                "boundary package",
                str(q),
                0.1875,
                [list(pair) for pair in sorted(pairs)],
                [row[0], *bidders],
                check,
                passed=changed and bidders in pairs,
            )
            for i, lot in enumerate("AB"):
                c = bidders[i] + "-" + lot
                correct_cash = None
                if c in rates:
                    correct_cash = credits.net(c, rates[c], q, vested)
                elif not options and bidders[i] == "HOLD":
                    correct_cash = Decimal(0)
                amount = numeric(row[3 + i])
                # Value the bidder actually selected, so a wrong package choice
                # alone does not also forfeit two correctly calculated amounts.
                want = (
                    str(correct_cash)
                    if correct_cash is not None
                    else "admitted bidder required"
                )
                got = str(amount) if amount is not None and changed else None
                if changed and correct_cash is not None and amount == correct_cash:
                    got = want  # Normalize equivalent spreadsheet numerals (e.g. 3938.0).
                add(
                    "handover",
                    "boundary net cash",
                    f"{q}/{lot}",
                    0.09375,
                    want,
                    got,
                    check,
                    passed=(
                        changed
                        and correct_cash is not None
                        and amount is not None
                        and abs(amount - correct_cash) <= Decimal("0.000001")
                    ),
                )
    for g in MAX:
        group = [a for a in atoms if a["group"] == g]
        assert abs(sum(a["maximum"] for a in group) - MAX[g]) < 1e-8
        base["groups"][g] = round(sum(a["earned"] for a in group), 6)
    base.update(version=version, total=round(sum(a["earned"] for a in atoms), 4))
    return base
