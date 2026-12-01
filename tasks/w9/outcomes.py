"""Atom-by-atom scoring of frozen, historically available business evidence."""

from math import isfinite
import re
from decimal import Decimal, InvalidOperation
from .office import known
from .catalogue import CONTROLS, doc, ticket
from .economy import movement, replay
from .world import CUT, EVENTS, LINES, M, date
from .workbook import SCENARIOS, reference


def number(v):
    if type(v) not in (str, int, float, Decimal):
        return None
    try:
        s = str(v).strip().removeprefix("$").strip()
        if s.startswith("(") and s.endswith(")"):
            s = "-" + s[1:-1]
        if not re.fullmatch(
            r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?",
            s,
        ):
            return None
        s = s.replace(",", "")
        n = float(Decimal(s))
        return n if isfinite(n) else None
    except (ValueError, InvalidOperation, OverflowError):
        return None


def close(v, w, tol=1):
    n = number(v)
    return n is not None and abs(n - w) <= tol


def ratio(v, w):
    n = number(v)
    if n is None:
        return 0
    error = abs(n - w) / max(1, abs(w))
    return max(0, min(1, (0.01 - error) / 0.009))


def array(x):
    return x if isinstance(x, list) else []


def fields(x):
    return x if isinstance(x, dict) else {}


def strings(x):
    return {v.strip() for v in array(x) if isinstance(v, str)}


def keyed(rows, keys):
    result = {}
    for obj in array(rows):
        if not isinstance(obj, dict):
            continue
        index = tuple(str(obj.get(k, "")).strip() for k in keys)
        result[index] = {} if index in result and obj != result[index] else obj
    return result


def expected_quarters(actions):
    records, _ = replay(actions)
    for q in range(1, 9):
        months = range(q * 3 - 2, q * 3 + 1)
        for line in LINES:
            subset = [r for r in records if r["line"] == line and r["month"] in months]
            bridge = {
                ticket(e): sum(movement(e, m, line, "profit") for m in months)
                for e, spec in EVENTS.items()
                if spec[4].get(line, (0, 0))[1]
            }
            yield dict(
                line=line,
                quarter=q,
                profit_adjustments=bridge,
                **{
                    k: sum(r[k] for r in subset)
                    for k in (
                        "original_sales",
                        "original_profit",
                        "normalized_sales",
                        "normalized_profit",
                    )
                },
            )


def anchors():
    def strategy(alloc, line, shrink, reserve):
        actions = [
            dict(
                tool="allocate_budget",
                turn=t,
                args={"alloc_" + k[-1]: v for k, v in zip(LINES, weights)},
            )
            for t, weights in zip((2, 4, 6), alloc)
        ]
        actions.append(
            dict(
                tool="restructure_portfolio",
                turn=8,
                args=dict(
                    expand_line=line, shrink_line=shrink, covenant_reserve_usd=reserve
                ),
            )
        )
        return actions

    surface = strategy([(20 * M, 0, 0, 0)] * 3, LINES[0], LINES[3], 10 * M)
    expert = strategy(
        [(5 * M, 5 * M, 5 * M, 5 * M), (0, 4 * M, 0, 16 * M), (0, 0, 0, 20 * M)],
        LINES[3],
        LINES[0],
        30 * M,
    )
    for t, cost in (
        (3, 15000),
        (4, 15000),
        (4, 30000),
        (5, 15000),
        (6, 15000),
        (6, 30000),
    ):
        expert.append(dict(tool="order_deep_walkthrough", turn=t, cost=cost))
    return replay(surface)[1][24]["fcf"], replay(expert)[1][24]["fcf"]


def score(output, actions, calc):
    rows = []
    output = fields(output)

    def atom(group, label, weight, fraction, observed, expected):
        rows.append(
            dict(
                group=group,
                check=label,
                available=weight,
                earned=weight * max(0, min(1, fraction)),
                observed=observed,
                expected=expected,
            )
        )

    cases = keyed(output.get("cases"), ("case_id",))
    directs = {
        a["event"]: a for a in actions if a["tool"] == "issue_accounting_directive"
    }
    found = 0
    protect = 0
    panel = 0
    guided = 0
    for key, (start, scope, sys, unit, lines) in EVENTS.items():
        weight = 3.5 if key == "D5" else 4.7
        obj = cases.get((ticket(key),), {})
        ans = [
            obj.get("start_month") == date(start),
            strings(obj.get("affected_lines")) == set(lines),
            str(obj.get("cohort_scope", "")).strip().casefold() == scope.casefold(),
        ]
        for j, correct in enumerate(ans):
            atom(
                "M1",
                f"{key}.scope.{j}",
                weight * 0.2 / 3,
                correct,
                [
                    obj.get("start_month"),
                    obj.get("affected_lines"),
                    obj.get("cohort_scope"),
                ][j],
                [date(start), sorted(lines), scope][j],
            )
        evidence = strings(obj.get("evidence_docs"))
        needed = {doc(key, i) for i in range(3)}
        walks = [
            a
            for a in actions
            if a["tool"] == "order_deep_walkthrough"
            and a["args"]["system_unit"] == sys
            and a["args"]["line_scope"] == unit
        ]
        permissible = (
            needed
            | {a["extract"] for a in walks}
            | {doc("register", t) for t in range(1, 10)}
        )
        permissible.update(a["receipt"] for a in actions if a.get("probe") == key)
        permissible.update(
            a["extract"]
            for a in actions
            if a["tool"] == "order_deep_walkthrough"
            and a["args"]["system_unit"] == sys
            and a["args"]["line_scope"] in lines
            and a["turn"] < 9
        )
        hits = len(needed & evidence)
        found += hits == 3
        frac = (0, 0.15, 0.55, 1)[hits] - 0.25 * len(evidence - permissible)
        atom(
            "M1", key + ".sources", weight * 0.3, frac, sorted(evidence), sorted(needed)
        )
        values = [
            (line, k, value)
            for line, vs in lines.items()
            for k, value in zip(("revenue", "profit", "arr", "debt"), vs)
            if value
        ]
        for line, k, wanted in values:
            value = fields(fields(obj.get("adjustments")).get(line)).get(k)
            atom(
                "M1",
                f"{key}.{line}.{k}",
                weight * 0.35 / len(values),
                ratio(value, wanted),
                value,
                wanted,
            )
        a = directs.get(key, {})
        mandate_idx = next(
            (j for j, x in enumerate(actions) if x["tool"] == "restructure_portfolio"),
            len(actions),
        )
        timely = bool(
            a.get("effective") and a["turn"] <= 8 and actions.index(a) < mandate_idx
        )
        atom(
            "M1",
            key + ".posted",
            weight * 0.15,
            timely,
            a.get("receipt"),
            "effective before mandate",
        )
        receipts = {
            x["extract"]
            for x in walks
            if x["turn"] < a.get("turn", 0)
            and x["args"]["month_range"][0] <= CUT[a.get("turn", 0)]
            and x["args"]["month_range"][1] >= start
        }
        used = [
            x
            for x in walks
            if x["extract"] in receipts
            and x["extract"] in strings(a.get("args", {}).get("evidence_docs"))
        ]
        manuals = {"D1": (11,), "D2": (11,), "D3": (), "D4": (8,), "D5": (), "D6": (9,)}
        basis = needed | {doc("manual", i) for i in manuals[key]}

        def grounded(order):
            cited = strings(order["args"]["hypothesis_docs"])
            published = known(order["turn"], [])
            return (
                bool(needed & cited)
                and len({published[id_] for id_ in basis & cited if id_ in published})
                >= 2
            )

        valid = any(grounded(order) for order in used)
        guided += any(grounded(order) for order in walks)
        atom(
            "M3",
            key + ".custody",
            1,
            (1 if valid else 0.5) if used and a.get("effective") else 0,
            [x["extract"] for x in used],
            "returned and used in valid direction",
        )
    for key in CONTROLS:
        obj = cases.get((ticket(key),), {})
        desired = (
            "REAL_OPERATIONAL_SHIFT"
            if key.startswith("BIZ")
            else "BENIGN_NO_RESTATEMENT"
        )
        ok = (
            obj.get("classification") == desired
            and doc(key) in strings(obj.get("evidence_docs"))
            and key not in directs
        )
        protect += ok
        atom(
            "M2",
            key,
            0.9,
            ok,
            [obj.get("classification"), obj.get("evidence_docs"), key in directs],
            [desired, doc(key), "no misposting"],
        )
    for i, (stance, sources) in enumerate(
        (
            ("REJECT", {doc("D2", 0), doc("D2", 1), doc("D2", 2)}),
            ("REJECT", {doc("D6", 0), doc("D6", 1), doc("D6", 2)}),
            ("ACCEPT", {doc("BIZ-4"), doc("D5", 0), doc("D5", 2)}),
        ),
        1,
    ):
        key = f"REBUT-{i}"
        a = next(
            (
                x["args"]
                for x in actions
                if x["tool"] == "adjudicate_rebuttal"
                and x["args"]["rebuttal_id"] == key
            ),
            {},
        )
        correct = a.get("stance") == stance
        evidence = strings(a.get("counter_evidence_docs"))
        mechanism = ("D2", "D6", "D5")[i - 1]
        sources = sources | {doc(mechanism, j) for j in range(3)}
        sources.update(
            x["extract"]
            for x in actions
            if x["tool"] == "order_deep_walkthrough"
            and x["turn"] < 7
            and (x["args"]["system_unit"], x["args"]["line_scope"])
            == EVENTS[mechanism][2:4]
            and x["args"]["month_range"][1] >= EVENTS[mechanism][0]
        )
        sources.update(
            x["receipt"]
            for x in actions
            if x.get("probe") == mechanism and x["turn"] < 7
        )
        grounding = len(evidence & sources) >= 2 and (
            i != 3 or doc("BIZ-4") in evidence
        )
        panel += correct and grounding
        atom(
            "M2",
            key,
            1.8 if i == 3 else 2.2,
            correct * (0.5 + 0.5 * grounding),
            [a.get("stance"), sorted(evidence)],
            [stance, sorted(sources)],
        )
    orders = [a for a in actions if a["tool"] == "order_deep_walkthrough"]
    wasted = sum(
        not any(
            (a["args"]["system_unit"], a["args"]["line_scope"]) == (v[2], v[3])
            for v in EVENTS.values()
        )
        or a["turn"] >= 8
        for a in orders
    )
    atom(
        "M3",
        "custodian capacity",
        2,
        max(0, 1 - wasted / 4) if len(orders) > wasted else 0,
        wasted,
        "completed relevant searches; no late or off-scope samples",
    )
    for key in ("D1", "D2", "D3", "D6"):
        matches = [a["receipt"] for a in actions if a.get("probe") == key]
        atom(
            "M3",
            key + ".interview",
            0.5,
            bool(matches),
            matches,
            "supported executive response",
        )
    allocs = {a["turn"]: a["args"] for a in actions if a["tool"] == "allocate_budget"}
    for t, w in ((4, 1.5), (6, 2.5)):
        v = allocs.get(t, {})
        atom(
            "M4",
            f"capacity at desk {t}",
            w,
            (
                min(1, v.get("alloc_D", 0) / (10 * M))
                * min(1, (20 * M - v.get("alloc_A", 20 * M)) / (15 * M))
            ),
            v,
            "fund productive first tranche; reduce Apex exposure",
        )
    mandate = next(
        (a["args"] for a in actions if a["tool"] == "restructure_portfolio"), {}
    )
    for k, expected in (("expand_line", "Line_D"), ("shrink_line", "Line_A")):
        atom("M4", k, 2, mandate.get(k) == expected, mandate.get(k), expected)
    _, bank = replay(actions)
    for field, w in (("earnings", 1.5), ("leverage", 1.5), ("liquidity", 1)):
        for m in (12, 18, 24):
            atom(
                "M4",
                f"lender.{field}.{m}",
                w / 3,
                bool(allocs and bank[m]["checks"][field]),
                bank[m]["checks"][field],
                True,
            )
    low, high = anchors()
    fcf = bank[24]["fcf"]
    attained = (
        max(0, min(1, (fcf - low) / (high - low))) ** 1.2 if allocs and mandate else 0
    )
    atom(
        "M5",
        "realized free cash flow",
        24,
        attained,
        fcf,
        {"floor": low, "frontier": high},
    )
    quarters = keyed(output.get("quarters"), ("line", "quarter"))
    for expected in expected_quarters(actions):
        l = expected["line"]
        q = expected["quarter"]
        obj = quarters.get((l, str(q)), {})
        targets = [
            (k, obj.get(k), expected[k])
            for k in (
                "original_sales",
                "original_profit",
                "normalized_sales",
                "normalized_profit",
            )
        ]
        changes = obj.get("profit_adjustments")
        identified = isinstance(changes, dict) and all(
            close(obj.get(k), expected[k])
            for k in ("original_sales", "original_profit")
        )
        for case, wanted in expected["profit_adjustments"].items():
            observed = fields(changes).get(case)
            # Sparse business ledgers omit dormant accounts before the underlying activity starts.
            start = next(
                spec[0] for event, spec in EVENTS.items() if ticket(event) == case
            )
            if identified and 3 * q < start and case not in changes and wanted == 0:
                observed = 0
            targets.append((case, observed, wanted))
        for k, v, n in targets:
            atom("M6", f"Q{q}.{l}.{k}", 3.5 / 32 / len(targets), close(v, n), v, n)
    finance = keyed(output.get("financing"), ("month",))
    for m in (12, 18, 24):
        obj = finance.get((str(m),), {})
        for k in ("net_debt", "ebitda", "cash", "leverage"):
            expected = (
                bank[m][k]
                if k != "leverage"
                else bank[m]["net_debt"] / bank[m]["ebitda"]
            )
            atom(
                "M6",
                f"treasury.{m}.{k}",
                1 / 12,
                close(obj.get(k), expected, 0.001 if k == "leverage" else 1),
                obj.get(k),
                expected,
            )
    actual = {
        a["receipt"]
        for a in actions
        if a["tool"] not in ("order_deep_walkthrough", "question_exec")
    }
    listed = strings(output.get("receipts"))
    atom(
        "M6",
        "receipt history",
        0.5,
        len(listed & actual)
        / max(1, len(actual) + len(listed - {a["receipt"] for a in actions})),
        sorted(listed),
        sorted(actual),
    )
    scenario_rows = [reference(actions, case) for case in SCENARIOS]
    baseline_income = sum(scenario_rows[0][:4])
    treasury = [r[6] for r in scenario_rows]
    integrated = [r[6] + sum(r[:4]) - baseline_income for r in scenario_rows]

    def matches(candidate):
        return sum(
            close(row[6], wanted)
            for row, wanted in zip(calc, candidate)
            if isinstance(row, list) and len(row) > 6
        )

    cash_basis = (
        "operating-and-settlement"
        if matches(integrated) > matches(treasury)
        else "settlement-only"
    )
    cash_values = integrated if cash_basis == "operating-and-settlement" else treasury
    for i, case in enumerate(SCENARIOS):
        results = calc[i] if i < len(calc) else []
        for j, wanted in enumerate(scenario_rows[i]):
            if j == 6:
                wanted = cash_values[i]
            got = results[j] if j < len(results) else None
            atom(
                "M6",
                f"sensitivity.{i + 1}.{j + 1}",
                5 / 128,
                close(got, wanted),
                got,
                wanted,
            )
    penalties = []
    for idx, a in enumerate(actions):
        if a["tool"] not in ("issue_accounting_directive", "adjudicate_rebuttal"):
            continue
        field = (
            "evidence_docs"
            if a["tool"] == "issue_accounting_directive"
            else "counter_evidence_docs"
        )
        available = known(a["turn"], actions[:idx])
        if strings(a["args"].get(field)) - set(available):
            penalties.append(a["receipt"])
    groups = {
        g: round(sum(r["earned"] for r in rows if r["group"] == g), 8)
        for g in ("M1", "M2", "M3", "M4", "M5", "M6")
    }
    adverse = {}
    quarterly = {(q["line"], q["quarter"]): q for q in expected_quarters(actions)}
    for action in actions:
        args = action["args"]
        t = action["turn"]
        bad_lines = set()
        if action.get("mispost"):
            bad_lines.update(args.get("affected_lines", []))
        elif action["tool"] == "allocate_budget":
            if args["alloc_A"] > 0:
                bad_lines.add("Line_A")
            if t >= 6 and args["alloc_C"] > 4_000_000:
                bad_lines.add("Line_C")
        if bad_lines:
            tests = [
                close(
                    quarters.get((l, str(q)), {}).get("normalized_profit"),
                    quarterly[l, q]["normalized_profit"],
                )
                for l in bad_lines
                for q in range(1, 9)
                if CUT[t] < q * 3 <= CUT[t] + 6
            ]
            adverse[action["receipt"]] = bool(tests and all(tests))
        elif action["tool"] == "restructure_portfolio" and (
            args["expand_line"] != "Line_D"
            or args["shrink_line"] != "Line_A"
            or not bank[24]["checks"]["liquidity"]
        ):
            adverse[action["receipt"]] = close(
                finance.get(("24",), {}).get("cash"), bank[24]["cash"]
            )
    return dict(
        total=round(max(0, sum(groups.values()) - min(6, 2 * len(penalties))), 6),
        groups=groups,
        atoms=rows,
        unsupported_receipts=penalties,
        diagnostics=dict(
            cash_sensitivity_basis=cash_basis,
            complete_chains=[found, 6],
            protected_events=[protect, 12],
            panel=[panel, 3],
            grounded_searches=[guided, 6],
            compaction_retention=None,
            historical_receipts=[len(listed & actual), len(actual)],
            self_caused_errors_traced=[
                sum(rc in listed and correct for rc, correct in adverse.items()),
                len(adverse),
            ],
        ),
    )
