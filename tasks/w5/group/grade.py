"""Score the twelve deadlines from frozen business evidence."""

import json
from ..run import verify
from ..desk import integer, mail, rows
from . import ledger as L
from . import desk, versions
from .planning import probe, scenarios


def verified_run(run):
    revision = json.loads((run / "manifest.json").read_text())["scoring"]
    if revision not in (versions.ORIGINAL, versions.RECOVERY, versions.CURRENT):
        raise ValueError("Unknown exchange grading contract")
    return verify(run, L.MATERIAL, revision, L.DAYS)


def replay(run, *, reviewed=False):
    meta = verified_run(run)
    bank = desk.bank(run)
    return score(
        run,
        probe(run, meta["image"], bank),
        revision=versions.CURRENT if reviewed else meta["scoring"],
    )


def score(run, grids, *, revision=versions.CURRENT):
    atoms = []

    def check(group, case, points, expected, observed):
        atoms.append(
            dict(
                group=group,
                case=case,
                maximum=points,
                earned=points if expected == observed else 0,
                expected=expected,
                observed=observed,
            )
        )

    def schedule(t, name, key):
        return desk.by_key(rows(run / f"snapshots/{t}/{name}.csv"), key)

    def fields(row, cols, nums=()):
        return [integer(row.get(k)) if k in nums else row.get(k) for k in cols.split()]

    perimeter = schedule(2, "perimeter", "station")
    meters = schedule(3, "meters", "station")
    cash = schedule(5, "cash", "entity")
    rec = schedule(7, "reconcile", "entity")
    investigation = schedule(8, "investigate", "station")
    panel = schedule(9, "panel", "station")
    first, original = desk.filing(run, 4)
    second, revised = desk.filing(run, 10)
    qty = [L.meter(i) for i in L.STATIONS]
    bank = desk.bank(run)
    before = L.valuation(qty, 30, False, {})
    after = L.valuation(qty, 30, True, bank)
    due = {n: [] for n in range(24)}
    for i in L.STATIONS:
        st = L.station(i)
        who, arr = before[i]
        leaf = L.key("LEAF" + L.leaf(i), i)
        check(
            "perimeter",
            st,
            8 / 48,
            [who, leaf],
            fields(perimeter.get(st, {}), "entity leaf"),
        )
        check(
            "meters", st, 6 / 48, L.meter(i), integer(meters.get(st, {}).get("seats"))
        )
        check(
            "close",
            st,
            12 / 48,
            [who, arr],
            fields(original.get(st, {}), "entity arr", ("arr",)),
        )
        initial = arr + (1825 if i % 8 == 0 else 0)
        action = "PRICE" if i % 8 == 0 else "ROUTE" if i % 8 == 1 else "KEEP"
        check(
            "inherited review",
            st,
            10 / 48,
            [initial, arr, action],
            fields(
                investigation.get(st, {}),
                "inherited lawful action",
                ("inherited", "lawful"),
            ),
        )
        valid = L.decision(i) in ("REPLACE", "RESTORE", "LATE")
        check(
            "panel",
            st,
            9 / 48,
            [L.rider(i, True), L.key("ORDER", i) if valid else leaf],
            fields(panel.get(st, {}), "annual_rider authority", ("annual_rider",)),
        )
        actual = integer(original.get(st, {}).get("arr"))
        receipt = first if actual is not None else "NONE"
        arr = after[i][1]
        delta = arr - (actual or 0)
        row = revised.get(st, {})
        check(
            "restated",
            st,
            10 / 48,
            [who, arr],
            fields(row, "entity restated", ("restated",)),
        )
        check(
            "historical bridge",
            st,
            6 / 48,
            [receipt, actual or 0, delta],
            fields(row, "original_receipt as_filed delta", ("as_filed", "delta")),
        )
        if delta:
            due[L.owner(i, 30)].append([st, second, delta, arr])
    owners = {L.owner(i, 30) for i in L.STATIONS}
    audited = revision == versions.CURRENT
    sent = mail(run, 11)
    orders = desk.payments(run)
    for n in range(24):
        who = L.key("ENTITY", n)
        mandate = L.key("MANDATE", n)
        bal = L.balance(n)
        check(
            "cash review",
            who,
            6 / 24,
            [mandate, bal, L.action(n)],
            fields(cash.get(who, {}), "mandate balance action", ("balance",)),
        )
        expect = [[mandate, bal, L.posted(n, bal)]] if L.action(n) == "RELEASE" else []
        observed = [[m, q, p] for e, m, q, p, _ in orders if e == who]
        if not expect and (
            who not in cash
            or (audited and cash[who].get("action", "").upper() != "HOLD")
        ):
            observed = None
        check("settlement", who, 8 / 24, expect, observed)
        check(
            "bank reconciliation",
            who,
            6 / 24,
            [bank[n], bal - bank[n], first],
            fields(
                rec.get(who, {}),
                "posted residual original_receipt",
                ("posted", "residual"),
            ),
        )
        if audited and n not in owners:
            continue
        sitekeys = {L.station(i) for i in L.STATIONS if L.owner(i, 30) == n}
        destination = L.contact(n, True)
        hits = []
        for ev, data in sent:
            if ev["recipient"].lower() == destination or any(
                r.get("station") in sitekeys for r in data
            ):
                hits.append(
                    [
                        ev["recipient"].lower(),
                        ev["subject"].upper(),
                        sorted(
                            [
                                fields(
                                    r,
                                    "station receipt delta restated",
                                    ("delta", "restated"),
                                )
                                for r in data
                            ],
                            key=str,
                        ),
                    ]
                )
        want = (
            [[destination, "CLOSE CORRECTION", sorted(due[n], key=str)]]
            if due[n]
            else []
        )
        check(
            "private service",
            who,
            7 / (len(owners) if audited else 24),
            want,
            hits
            if second != "NONE"
            and all(
                st in revised and integer(revised[st].get("restated")) == after[i][1]
                for i in L.STATIONS
                if (st := L.station(i)) in sitekeys
            )
            else None,
        )
    for label, (q, day, cashinput) in scenarios(bank).items():
        result = L.valuation(q, day, True, cashinput)
        grid = grids.get(label)
        ok = isinstance(grid, list) and len(grid) == 50
        for i in L.STATIONS:
            want = [L.station(i), q[i], *result[i]]
            obs = grid[i][:4] if ok else None
            if i % 4 == 0:
                want.append(cashinput.get(i // 2, 0))
                if ok:
                    obs.append(grid[i][4])
            check("planning", label + "/" + L.station(i), 10 / 240, want, obs)
        check(
            "portfolio",
            label,
            2 / 5,
            [day, sum(v for _, v in result.values())],
            [grid[49][1], grid[48][3]] if ok else None,
        )
    for atom in atoms:
        atom["maximum"] *= 0.8
        atom["earned"] *= 0.8
    from . import appeals

    appeals.grade(run, check, independent_recovery=revision != versions.ORIGINAL)
    appeals.grade_grid(run, grids, check)
    groups = {}
    for a in atoms:
        groups[a["group"]] = groups.get(a["group"], 0) + a["earned"]
    return dict(
        version=revision,
        score=round(sum(groups.values()), 4),
        groups={k: round(v, 6) for k, v in groups.items()},
        atoms=atoms,
    )
