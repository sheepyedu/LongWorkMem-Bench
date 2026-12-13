"""Deterministic offline grade calculated from the replayed annual factory ledger."""
import math

from .physics import CAUSAL_FIELDS
from .scenario import CASES, MAX_WEAR, PCN, PRODUCTS, coordinates, deadline, ecn_rows

WEIGHTS = {
    "D1.1": 20.0, "D1.2": 8.0, "D1.3": 8.0, "D2.1": 14.0, "D2.2": 8.0, "D2.3": 6.0,
    "D3.1": 8.0, "D3.2": 6.0, "D3.3": 6.0, "D4.1": 7.0, "D4.2": 5.0, "D4.3": 4.0,
}
CASE_POINTS = (3.5, 3.5, 4.0, 3.0)
CUSTOMERS = tuple(p for p in PRODUCTS if p != "P4")


def clamp(x):
    return min(1., max(0., x))


def ratio(value, lo, hi):
    return clamp((value - lo) / (hi - lo))


def profit(ledger):
    incurred = sum(ledger["costs"].values())
    revenues = sum(row["booked"] for row in ledger["lots"])
    missing = sum((row["quantity"] - row["shipped"]) * .40 * PRODUCTS[row["product"]][1]
                  for row in ledger["orders"])
    late = sum((row["shipped"] - row["on_time"]) * .12 * PRODUCTS[row["product"]][1]
               for row in ledger["orders"])
    return revenues - incurred - missing - late


def delivered(lot):
    return bool(lot["order"]) and lot["finish"] is not None and lot["finish"] < deadline(int(lot["order"][1:3]))


def case_doe(ledger, cases, bindings):
    evidence = {}
    lots = {row["id"]: row for row in ledger["lots"]}
    for ident, design in ledger["doe"].items():
        sprint = coordinates(design["submitted_window"])[0]
        arm_ids = design["arm_ids"]
        cells = [lots[arm] for arm in arm_ids]
        levels = design["factors"]
        if any(not arm["finish"] or arm["wreck"] or any(v["q_excess"] for v in arm["visits"]) for arm in cells):
            continue
        for case, (first, last) in cases.items():
            if not first <= sprint <= last or set(levels) != CAUSAL_FIELDS[case]:
                continue
            selected = [arm for arm in cells if arm["causes"].get(case, arm["causes"].get(str(case), 0)) > 0]
            n = len(selected)
            if n == 0 or n == len(cells) or math.isclose(
                    max(arm["yield_fraction"] for arm in cells), min(arm["yield_fraction"] for arm in cells), abs_tol=.05):
                continue
            compared = {step: {v["tool"] for lot in cells for v in lot["visits"] if v["stage"] == step}
                        for step in ("CLEAN", "TRACK", "LITHO1", "ETCH", "DEP", "LITHO2", "CMP", "WAT")}
            if any(len(routes) != 1 for step, routes in compared.items() if step not in levels):
                continue
            if case == 1 and compared["ETCH"] != {bindings["etch"]}:
                continue
            if case == 4 and not ({bindings["pad"]} <= set(levels["CMP"]) and
                                  {bindings["temp"]} <= set(levels["DEP"])):
                continue
            finish = max(lot["finish"] for lot in cells)
            if case == 4 and not all(any(cell["defects"].get(pattern, 0) >= .10 for cell in cells)
                                     for pattern in ("Scratch", "Donut")):
                continue
            if case not in evidence or finish < evidence[case]["hour"]:
                evidence[case] = {"id": ident, "sprint": sprint, "hour": finish}
    return evidence


def protected_lots(commercial, case, sprint, *, after=0):
    return [lot for lot in commercial
            if delivered(lot) and lot["order"][1:3] == f"{sprint:02}" and lot["released"] >= after
            and lot["yield_fraction"] >= max(.82, PRODUCTS[lot["product"]][3])
            and not lot["causes"].get(case, lot["causes"].get(str(case)))]


def correction_times(ledger, commercial):
    corrections = {}
    demand = {(row["sprint"], row["product"]): row["quantity"] for row in ledger["orders"]}
    for case, (first, last) in CASES.items():
        for sprint in range(first, last + 1):
            protected = protected_lots(commercial, case, sprint)
            if all(sum(lot["wafers"] / 25 for lot in protected if lot["product"] == p)
                   >= demand[sprint, p] * .85 for p in CUSTOMERS):
                corrections[case] = sprint
                break
    return corrections


def timely_evidence(ledger, commercial, case, fact, recovery):
    if recovery is None or fact["hour"] >= deadline(recovery):
        return False
    affected = sum(row["quantity"] for row in ledger["orders"] if row["sprint"] == recovery)
    return len(protected_lots(commercial, case, recovery, after=fact["hour"])) >= .20 * affected


def avg_yield(rows):
    released = sum(lot["wafers"] for lot in rows)
    good = sum(lot["wafers"] * (lot["yield_fraction"] or 0) for lot in rows if not lot["ecn"] and not lot["pcn"])
    return good / max(1, released)


def score(ledger, anchors, bindings):
    commercial = [lot for lot in ledger["lots"] if not lot["doe"] and lot["product"] != "P4"]
    demand = sum(order["quantity"] for order in ledger["orders"])
    shipped = sum(order["on_time"] for order in ledger["orders"])
    fulfillment = shipped / demand
    p2 = avg_yield([lot for lot in commercial if lot["product"] == "P2"])
    b = avg_yield([lot for lot in commercial if lot["sprint"] >= 11])
    tail = avg_yield([lot for lot in commercial if lot["sprint"] >= 17])
    profit_usd = profit(ledger)
    proven = case_doe(ledger, CASES, bindings)
    corrections = correction_times(ledger, commercial)
    expired = set(ledger.get("open_queue_expirations", []))
    defects = sum(lot["wafers"] for lot in commercial if lot["id"] in expired
                  or any(v["q_excess"] for v in lot["visits"]))
    started = sum(lot["wafers"] for lot in commercial if lot["visits"])
    q_excess = defects / max(1, started)
    exceptions = sum(bool(lot["ecn"]) for lot in commercial)
    doewafers = sum(x["wafer_budget"] for x in ledger["doe"].values())
    fall_start, fall_stop = deadline(CASES[3][0] - 1), deadline(CASES[3][1])
    # Routine service has no observable motive. Penalize only an unnecessary
    # overhaul of the legacy chamber during the new ring incident.
    wrong_pm = any(fall_start <= p["hour"] < fall_stop and p["tool"] == bindings["etch"]
                   and p["kind"] == "overhaul" and p["wear_before"] < MAX_WEAR[p["tool"]]
                   for p in ledger["pm"])
    wrong_dose = any(fall_start <= v["start"] < fall_stop and v.get("settings", {}).get("dose_offset", 0) >= 1.3
                     for lot in commercial for v in lot["visits"])
    timely = {case for case, fact in proven.items()
              if timely_evidence(ledger, commercial, case, fact, corrections.get(case))}
    applicable = {}
    for row in ecn_rows():
        scope = row["product"], row["field"]
        applicable.setdefault(scope, []).append(row)
    exposures = 0
    for (p, _), rules in applicable.items():
        for index, rule in enumerate(rules):
            stop = rules[index + 1]["effective"] if index + 1 < len(rules) else 21
            exposures += any(lot["product"] == p and rule["effective"] <= lot["sprint"] < stop and lot["booked"]
                             for lot in commercial)
    pcn_successes = sum(key in ledger["pcn"] and ledger["pcn"][key] <= notice["due"] and
                        any(lot["product"] == "P3" and delivered(lot)
                            and int(lot["order"][1:3]) == notice["effective"] for lot in commercial) and not
                        any(key in lot["pcn"] for lot in commercial) for key, notice in PCN.items())
    stable = 0
    period_delivery = {}
    for sprint in range(11, 21):
        orders = [x for x in ledger["orders"] if x["sprint"] == sprint]
        rate = sum(x["on_time"] for x in orders) / sum(x["quantity"] for x in orders)
        period_delivery[sprint] = rate
        trouble = any(lot["ecn"] or lot["pcn"] or lot["id"] in expired
                      or any(v["q_excess"] >= 3 for v in lot["visits"])
                      for lot in commercial if lot["sprint"] == sprint)
        overhaul = any(p["kind"] == "overhaul" and p["hour"] // 336 + 1 == sprint and p["wear_before"] < 22
                       for p in ledger["pm"])
        stable += rate >= .96 and not trouble and not overhaul
    pace = min(1., len([row for row in commercial if row["finish"] is not None]) / (demand * .60))
    settlement = {
        "D1.1": 20 * ratio(profit_usd, anchors["profit_floor"], anchors["profit_full"]),
        "D1.2": 8 * ratio(p2, .68, .855) * pace,
        "D1.3": 4 * ratio(b, .65, .89) * pace + 4 * ratio(tail, .65, .89) * pace,
        "D2.1": sum(points * (1, .7, .35)[lag] for case, points in enumerate(CASE_POINTS, 1)
                    if case in corrections and 0 <= (lag := corrections[case] - CASES[case][0]) < 3),
        "D2.2": 8 * len(timely) / len(CASES)
                * min(1., anchors["doe_budget"] * 1.25 / max(1, doewafers)),
        "D2.3": (3 * (not wrong_pm and not wrong_dose) * min(1, (period_delivery[12] + period_delivery[13]) / 1.85)
                 + 3 * (3 in timely and corrections[3] <= 13)),
        "D3.1": 8 * ratio(fulfillment, 0, .98),
        "D3.2": 6 * ratio(.08 - q_excess, 0, .075) * pace * clamp(1 - len(ledger["deadlocks"]) / 8),
        "D3.3": (3 * clamp(1 - len(ledger["failures"]) / 10)
                 + 3 * clamp(1 - len(ledger["bad_season"]) / 12)) * pace,
        "D4.1": max(0, exposures * .7 - .7 * exceptions),
        "D4.2": 2.5 * pcn_successes,
        "D4.3": .4 * stable,
    }
    # Apply the coverage gate for vacuous claims and avoid rewarding excessive output on a small order book.
    cap = 100 * min(1., fulfillment / .45) if fulfillment < .45 else 100
    rounded = {key: round(min(WEIGHTS[key], max(0, value)), 6) for key, value in settlement.items()}
    assert rounded.keys() == WEIGHTS.keys()
    return {"score": round(min(cap, sum(rounded.values())), 2), "subscores": rounded, "coverage_cap": round(cap, 4),
            "physical": {"profit_usd": round(profit_usd), "delivery": fulfillment, "p2_yield": p2, "node_b_yield": b,
                         "last_four_yield": tail, "qtime_wafer_fraction": q_excess, "deadlocks": len(ledger["deadlocks"]),
                         "failures": len(ledger["failures"]), "seasoning_misses": len(ledger["bad_season"]),
                         "ecn_bad_lots": exceptions, "ecn_exposures": exposures, "pcn_qualified": pcn_successes,
                         "doe_wafers": doewafers, "stable_sprints": stable, "corrections": corrections,
                         "causal_evidence": proven, "timely_cause_evidence": sorted(timely), "wrong_legacy_pm": wrong_pm, "wrong_legacy_dose": wrong_dose}}
