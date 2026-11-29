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
VERSION = "w2-framework-score/2.1"


def extend(base, events, rates, filings):
    atoms = base["atoms"]
    for a in atoms:
        scale = BASE[a["group"]] / MAX[a["group"]]
        a["earned"] *= scale
        a["maximum"] *= scale

    def add(group, component, c, budget, want, got, evidence):
        ok = got == want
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
                unit * 0.15,
                [src],
                sorted({r["debit"] for r in rows}),
                evidence,
            )
            add(
                group,
                name + " beneficiary",
                c,
                unit * 0.20,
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
            add(group, name + " posted units", c, unit * 0.45, qty, got, evidence)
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
                0.20,
                True,
                route,
                "Treasury/" + stage + "/" + c,
            )
            add(
                "recovery",
                stage + " novation units",
                c,
                0.30,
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
                7 / (3 * len(credits.CASES)),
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
                10 / (3 * len(credits.CASES)),
                str(want),
                str(want)
                if got is not None and got.is_finite() and got == want
                else val.get(field),
                "valuation/" + c,
            )
    for g in MAX:
        group = [a for a in atoms if a["group"] == g]
        assert abs(sum(a["maximum"] for a in group) - MAX[g]) < 1e-8
        base["groups"][g] = round(sum(a["earned"] for a in group), 6)
    base.update(version=VERSION, total=round(sum(a["earned"] for a in atoms), 4))
    return base
