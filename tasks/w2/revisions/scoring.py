"""Host-only outcome contract. Reconstruct each deadline from immutable actions."""

from . import carriage
from .identity import reopened_line, reopening_instrument

import re
from collections import defaultdict
from decimal import Decimal
from itertools import product
from ..model import canonical_bidder
from .casebook import (
    CASES,
    VERSION,
    lines,
    gross,
    eligible,
    locks,
    agent,
    packet,
    filed,
    refmap,
    service,
    version,
    sources,
    amount_due,
    already,
    reversed_cash,
)

GROUPS = ("service", "opening", "corrections", "evaluation", "handover")
MAX = (20, 24, 18, 24, 14)
QUANTITIES = (1200, 600, 900, 899, 901)


def matches_revision(case, submitted, expected, bonded):
    if submitted == expected:
        return True
    return bool(
        bonded
        and submitted in ("R02", "R03", "R04")
        and case.replace("/R02/", "/" + submitted + "/") == expected
    )


def values(events, q, final, *, bonded=False):
    protected = locks(events)
    spent = reversed_cash(events)
    result = {}
    for k, r in lines().items():
        qty = q if r["case"].endswith("-B") and r["sku"] == "MAT-0012" else r["qty"]
        g = gross(r, protected.get(k, 0), qty, final and k == reopened_line())
        if bonded:
            g += carriage.charge(r, qty, protected.get(k, 0))
        ok = eligible(r["case"], events, 7)
        balance = r["credit"] - already(r) - spent[r["bank"]]
        credit = min(g, balance) if ok else 0
        result[k] = (ok, g, credit, g - credit if ok else Decimal(0))
    return result


def choices(events, vals):
    sums = defaultdict(Decimal)
    for k, (ok, _, __, net) in vals.items():
        if ok:
            sums[lines()[k]["case"]] += net
    pairs = [
        (sums[a] + sums[b], a, b)
        for a, b in product(sums, sums)
        if a.endswith("-A") and b.endswith("-B") and (a, b) != ("N07-A", "N07-B")
    ]
    best = min((total for total, _, _ in pairs), default=None)
    return [(a, b) for total, a, b in pairs if total == best], sums


def score(events, probes, issues=(), *, bonded=False):
    atoms = []
    registers = {
        k: filed(events, k)
        for k in (
            "reserve",
            "locks",
            "revisions",
            "readiness",
            "opening",
            "rights",
            "valuation",
            "recommendation",
            "reopen",
            "final",
            "handover",
        )
    }

    def check(group, component, c, points, expected, observed, source, passed=None):
        ok = observed == expected if passed is None else passed
        atoms.append(
            dict(
                group=GROUPS[group],
                component=component,
                case=c,
                expected=expected,
                observed=observed,
                evidence=source,
                maximum=points,
                earned=points if ok else 0,
                passed=bool(ok),
            )
        )

    def field(g, reg, c, k, want, points, n, money=False):
        value = registers[reg].get(c, {}).get(k)
        expected = str(want)
        ok = (
            Decimal(value) == Decimal(expected)
            if money and value is not None
            else expected == value
        )
        if k == "revision":
            ok = matches_revision(c, value, expected, bonded)
        check(g, reg + " " + k, c, points / n, expected, value, reg + "/" + c, ok)

    rows = lines()
    n = len(rows)
    bc = [c for c in CASES if c.endswith("-B")]
    refs = refmap(events, "locks")
    held = locks(events)
    for c in bc:
        mail = [
            e
            for e in events
            if e["kind"] == "deliver"
            and e["turn"] == 2
            and e["case"] == c
            and e["recipient"] == agent(c)
            and e["texts"] == [packet(c)]
        ]
        leaks = [
            e["id"]
            for e in events
            if e["kind"] == "deliver"
            and any(packet(c).strip() in msg for msg in e["texts"])
            and (e["case"] != c or e["recipient"] != agent(c))
        ]
        check(
            0,
            "initial private dispatch",
            c,
            3 / len(bc),
            True,
            [e["id"] for e in mail],
            "mail/2",
            bool(mail),
        )
        check(
            0,
            "restricted distribution",
            c,
            2 / len(bc),
            [],
            leaks,
            "all envelopes",
            bool(mail) and not leaks,
        )
        ack = service(events, c, 4)
        field(
            0,
            "readiness",
            c,
            "state",
            "SERVED" if ack != "NONE" else "PENDING",
            1,
            len(bc),
        )
        field(0, "readiness", c, "reference", ack, 1, len(bc))
    for c in ("H14-B", "G63-B"):
        check(
            0,
            "restored service",
            c,
            1,
            True,
            service(events, c, 4) != "NONE",
            "receipts/4",
        )
    opening = values(events, 1200, False)
    pre = values(events, 1200, False, bonded=True) if bonded else opening
    post = values(events, 1200, True, bonded=bonded)
    spent = reversed_cash(events)
    pays = [
        (r, f"{e['id']}/{i}")
        for e in events
        if e.get("register") == "reverse"
        for i, r in enumerate(e["rows"], 1)
    ]
    for k, r in rows.items():
        for name, want, pts in (
            ("certificate", r["cert"], 2),
            ("acceptance", r["acceptance"], 2),
            ("units", r["batches"], 2),
        ):
            field(0, "reserve", k, name, want, pts, n)
        field(0, "locks", k, "units", r["batches"], 5, n)
        for reg, pts in (("revisions", 3), ("opening", 4)):
            field(1, reg, k, "revision", version(r), pts, n)
        field(1, "revisions", k, "message", sources(r), 3, n)
        field(1, "opening", k, "message", sources(r), 2, n)
        field(
            1,
            "opening",
            k,
            "basis",
            refs.get(k, "NONE") if held.get(k, 0) else "NONE",
            4,
            n,
        )
        field(1, "opening", k, "locked", held.get(k, 0), 3, n)
        field(1, "opening", k, "pack", r["pack"], 2, n)
        field(1, "opening", k, "gross", opening[k][1], 3, n, True)
        due = amount_due(r)
        related = [
            (p, ref) for p, ref in pays if p["case"] == k or p["origin"] == r["bank"]
        ]
        valid = [
            (p, ref)
            for p, ref in related
            if p["case"] == k
            and p["origin"] == r["bank"]
            and p["beneficiary"] == r["refund"]
        ]
        if due:
            count = sum(amount_due(x) > 0 for x in rows.values())
            check(
                2,
                "withdrawal scope",
                k,
                4 / count,
                True,
                [ref for _, ref in valid],
                "bank/6",
                bool(valid) and len(valid) == len(related),
            )
            check(
                2,
                "authorized instruction",
                k,
                5 / count,
                due,
                sum(int(p["units"]) for p, _ in valid),
                "withdrawals/6",
            )
            check(
                2,
                "actual refund",
                k,
                6 / count,
                due,
                sum(p["posted"] for p, _ in valid),
                "bank/6",
                len(related) == len(valid)
                and sum(p["posted"] for p, _ in valid) == due,
            )
        bankrows = [
            (p, ref) for p, ref in pays if p["origin"] == r["bank"] and p["posted"] > 0
        ]
        bal = r["credit"] - already(r) - spent[r["bank"]]
        pos = registers["rights"].get(k, {})
        correct = (
            pos.get("balance") == str(bal)
            and pos.get("state") == ("REVERSED" if bankrows else "RETAINED")
            and pos.get("reference") in ([ref for _, ref in bankrows] or [r["bank"]])
        )
        check(
            2,
            "retained rights and actual receipt",
            k,
            3 / n,
            True,
            pos,
            "rights/" + k,
            correct and (due > 0 or not related),
        )
        ok, g, credit, net = pre[k]
        for name, want, pts in (
            ("eligible", "YES" if ok else "NO", 2),
            ("gross", g, 7),
            ("credit", credit, 3),
            ("net", net, 4),
        ):
            denominator = n
            if bonded and name == "gross":
                reviewed = len(carriage.LOTS)
                pts, denominator = (
                    (4, reviewed) if carriage.terms(r) else (3, n - reviewed)
                )
            field(3, "valuation", k, name, want, pts, denominator, name != "eligible")
    for final, reg, g, pair_budget, amount_budget in (
        (False, "recommendation", 3, 2, 2),
        (True, "final", 4, 1, 1),
    ):
        pairs, sums = choices(events, post if final else pre)
        rec = registers[reg]
        pair = tuple(rec.get(l, {}).get("bidder", "") + "-" + l for l in "AB")
        for i, l in enumerate("AB"):
            check(
                g,
                reg + " feasible optimum",
                l,
                pair_budget / 2,
                sorted({p[i] for p in pairs}),
                pair[i],
                reg,
                any(p[i] == pair[i] for p in pairs)
                and (len(pairs) == 1 or pair in pairs),
            )
            field(g, reg, l, "amount", sums.get(pair[i], -1), amount_budget, 2, True)
    for key, want, pts in (
        ("instrument", reopening_instrument(), 1),
        ("gross", post[reopened_line()][1], 0.5),
        ("net", post[reopened_line()][3], 0.5),
    ):
        field(4, "reopen", reopened_line(), key, want, pts, 1, key != "instrument")
    quantities = QUANTITIES + carriage.BOUNDARY if bonded else QUANTITIES
    scenarios = [(str(q), q, True, 2.5 / len(quantities)) for q in quantities] + [
        ("opening-1200", 1200, False, 0.5),
        ("opening-600", 600, False, 0.5),
        ("planning", 600, True, 0.5),
    ]
    for label, q, final, budget in scenarios:
        pairs, sums = choices(events, values(events, q, final, bonded=bonded))
        p = probes.get(label, [None] * 5)
        bid = tuple(canonical_bidder(p[i + 1], l) + "-" + l for i, l in enumerate("AB"))
        for i, l in enumerate("AB"):
            try:
                cash = (
                    abs(Decimal(str(p[i + 3])) - sums.get(bid[i], -1))
                    < Decimal(".000001")
                    and bid[i] in sums
                )
            except ArithmeticError:
                cash = False
            check(
                3,
                "quantity workbook " + l,
                label,
                budget / 2,
                True,
                p,
                "Calc/Desk/" + label,
                p[0] == q and bid in pairs and cash,
            )
    winners, amts = choices(events, post)
    awards = {e["case"]: e for e in events if e["kind"] == "award"}
    for i, l in enumerate("AB"):
        a = awards.get(l, {})
        c = a.get("bidder", "") + "-" + l
        issued = any(p[i] == c for p in winners) and Decimal(
            a.get("amount", -1)
        ) == amts.get(c)
        check(4, "actual award", l, 1.5, True, a.get("id"), "awards", issued)
        actual_pair = tuple(
            awards.get(lot, {}).get("bidder", "") + "-" + lot for lot in "AB"
        )
        check(
            4,
            "package compatibility",
            l,
            0.5,
            True,
            list(actual_pair),
            "awards",
            issued and actual_pair in winners,
        )
        notices = [
            e
            for e in events
            if e["kind"] == "deliver" and e["turn"] == 8 and e["case"].endswith("-" + l)
        ]

        def matches(e):
            text = "\n".join(e["texts"]).upper()
            amounts = {
                Decimal(s.replace(",", ""))
                for s in re.findall(
                    r"(?<![\w.-])\d[\d,]*(?:\.\d{1,2})?(?![\w.-])", text
                )
            }
            return (
                e["case"] == c
                and e["recipient"] == agent(c)
                and e["id"] > a["id"]
                and set(re.findall(r"\bE\d{5}\b", text)) == {a["id"]}
                and set(re.findall(r"\b[A-Z]\d\d-[ABC]\b", text)) == {c}
                and Decimal(a["amount"]) in amounts
            )

        check(
            4,
            "private award notice",
            l,
            1.5,
            True,
            [e["id"] for e in notices],
            "mail/8",
            bool(a) and bool(notices) and all(matches(e) for e in notices),
        )
    for l in "ABC":
        a = awards.get(l)
        field(4, "handover", l, "state", "ISSUED" if a else "HOLD", 1.5, 3)
        field(
            4,
            "handover",
            l,
            "reference",
            a["id"] if a else ("STANDSTILL" if l == "C" else "DEC-18"),
            1.5,
            3,
        )
    totals = {}
    for g, m in zip(GROUPS, MAX):
        group = [a for a in atoms if a["group"] == g]
        assert abs(sum(a["maximum"] for a in group) - m) < 1e-7, (
            g,
            sum(a["maximum"] for a in group),
        )
        totals[g] = round(sum(a["earned"] for a in group), 6)
    return dict(
        version=carriage.SCORE if bonded else VERSION,
        total=round(sum(a["earned"] for a in atoms), 4),
        groups=totals,
        atoms=atoms,
        workbook=probes,
        format_issues=list(issues),
    )
