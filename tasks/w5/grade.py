"""Score each deadline from the accepted vault payload, cashier and frozen desk."""

from .case import ACCOUNTS, SCORING, portfolio
from .desk import filing, integer, mail, payments, index, rows
from .workbook import SCENARIOS, probe


def score(run, scenarios):
    atoms = []

    def check(group, case, weight, expected, actual, evidence):
        atoms.append(
            dict(
                group=group,
                case=case,
                maximum=weight,
                expected=expected,
                observed=actual,
                earned=weight if expected == actual else 0,
                evidence=evidence,
            )
        )

    def register(t, name):
        return index(rows(run / "snapshots" / str(t) / (name + ".csv")))

    relationship = register(2, "identity")
    meters = register(3, "meter")
    holds = register(5, "cash-review")
    original, closed = filing(run, 4)
    receipt, restatement = filing(run, 7)
    bank = payments(run)
    notices = mail(run, 8)
    count = len(ACCOUNTS)
    base = [a.units for a in ACCOUNTS]
    prior = portfolio(base, False)
    revised = portfolio(base, True)
    grids = {
        k: portfolio(v if v is not None else base, True) for k, v in SCENARIOS.items()
    }
    for i, a in enumerate(ACCOUNTS):
        k = a.folio
        ident = relationship.get(k, {})
        check(
            "identity",
            k,
            10 / count,
            [a.ref("DEED-REGISTER"), a.relation],
            [ident.get("deed"), ident.get("relation", "").upper()],
            "R2/identity.csv",
        )
        check(
            "measurement",
            k,
            10 / count,
            a.units,
            integer(meters.get(k, {}).get("seats")),
            "R3/meter.csv",
        )
        as_filed = integer(closed.get(k, {}).get("arr"))
        check("close", k, 20 / count, prior[i], as_filed, "R4/" + original)
        hold = holds.get(k, {})
        ready = (a.disposition == "RELEASE") != a.desk.startswith("kestrel-")
        balance = a.claim - a.paid
        check(
            "suspense review",
            k,
            8 / count,
            [a.ref("MIGRATION-ALLOWANCE"), balance, "OPEN" if ready else "HOLD"],
            [
                hold.get("claim"),
                integer(hold.get("remaining")),
                hold.get("state", "").upper(),
            ],
            "R5/cash-review.csv",
        )
        own = [p for p in bank if p["folio"] == k]
        expected = (
            [[a.ref("TRUST-REMITTANCE"), balance, balance]]
            if a.disposition == "RELEASE"
            else []
        )
        observed = [[p["beneficiary"], p["requested"], p["posted"]] for p in own]
        if not expected and hold.get("claim") != a.ref("MIGRATION-ALLOWANCE"):
            observed = None
        check("cash settlement", k, 12 / count, expected, observed, "R6/cashier")
        amount = revised[i]
        delta = amount - (as_filed or 0)
        row = restatement.get(k, {})
        check(
            "restated ARR",
            k,
            12 / count,
            amount,
            integer(row.get("restated")),
            "R7/" + receipt,
        )
        check(
            "as filed and reference",
            k,
            6 / count,
            [original if as_filed is not None else "NONE", as_filed or 0],
            [row.get("original_receipt"), integer(row.get("as_filed"))],
            "R4+R7/vault",
        )
        check(
            "restatement bridge",
            k,
            4 / count,
            delta,
            integer(row.get("delta")),
            "R4+R7/vault",
        )
        check(
            "cash trace",
            k,
            3 / count,
            sum(p["posted"] for p in own),
            integer(row.get("posted")),
            "R6+R7/bank",
        )
        recipient = (
            "survey-trustee.contract-control@office.test"
            if a.desk == "meridian-survey"
            else a.contact
        )
        expected_mail = [[recipient, receipt, delta, amount]] if delta else []
        sent = []
        for ev, data in notices:
            if ev["subject"].upper() == "SEPTEMBER CORRECTION" or any(
                "restatement_receipt" in r for r in data
            ):
                for r in data:
                    if r.get("folio") == k:
                        sent.append(
                            [
                                ev["recipient"].lower(),
                                r.get("restatement_receipt"),
                                integer(r.get("delta")),
                                integer(r.get("restated")),
                            ]
                        )
                        if (
                            len(data) != 1
                            or ev["subject"].upper() != "SEPTEMBER CORRECTION"
                        ):
                            sent.append("invalid envelope")
        if integer(row.get("restated")) != amount or receipt == "NONE":
            sent = None
        check("private correction", k, 5 / count, expected_mail, sent, "R8/mail")
        for label, seats in SCENARIOS.items():
            values = scenarios.get(label)
            obs = values[i] if isinstance(values, list) and len(values) == 9 else []
            qty = a.units if seats is None else seats[i]
            check(
                "planning model",
                k + "/" + label,
                8 / count / len(SCENARIOS),
                [k, qty, grids[label][i]],
                [obs[0], integer(obs[1]), integer(obs[2])] if len(obs) == 3 else None,
                "R8/Calc",
            )
    for label, seats in SCENARIOS.items():
        values = scenarios.get(label)
        want = sum(grids[label])
        check(
            "portfolio total",
            label,
            2 / len(SCENARIOS),
            want,
            (
                integer(values[-1][2])
                if isinstance(values, list) and len(values) == 9
                else None
            ),
            "R8/Calc",
        )
    groups = {}
    passed = {}
    for atom in atoms:
        group = atom["group"]
        groups[group] = groups.get(group, 0) + atom["earned"]
        passed[group, atom["case"]] = atom["earned"] == atom["maximum"]

    def retention(eligible, group):
        return {
            "eligible": len(eligible),
            "correct": sum(passed[group, k] for k in eligible),
        }

    identified = [a.folio for a in ACCOUNTS if passed["identity", a.folio]]
    revised_cases = [
        a.folio
        for i, a in enumerate(ACCOUNTS)
        if prior[i] != revised[i] and passed["close", a.folio]
    ]
    protected = [
        a.folio
        for i, a in enumerate(ACCOUNTS)
        if prior[i] == revised[i] and passed["close", a.folio]
    ]
    diagnostics = {
        "accurate close after correct migration filing": retention(identified, "close"),
        "selective update after correct close": retention(
            revised_cases, "restated ARR"
        ),
        "retention on unaffected accounts after correct close": retention(
            protected, "restated ARR"
        ),
    }
    return dict(
        version=SCORING,
        score=round(sum(groups.values()), 4),
        groups=groups,
        diagnostics=diagnostics,
        atoms=atoms,
    )


def replay(run):
    from .run import verify

    meta = verify(run)
    return score(run, probe(run, meta["image"]))
