"""Host optimiser: enumerate four-book tidal convoys, then solve the shared cash constraint."""

from .engine import bond_fee, fuel_limit, rebate, trips
from .world import WEATHER, WEIGHTS


def best_sailing(p, group, mode, weather):
    options = [tuple(trips(p, row, mode, weather).values()) for row in group]
    limit = fuel_limit(p, group)
    # Only the threshold and credit are shared inside a convoy.
    bonuses = [rebate(p, group, n) for n in range(1 + sum(b["tons"] for b in group))]
    best = -1
    plan = []

    def visit(i, used, fuel, tons, margin, selected):
        nonlocal best, plan
        if i == len(options):
            value = margin + bonuses[tons]
            if value > best:
                best, plan = value, selected.copy()
            return
        visit(i + 1, used, fuel, tons, margin, selected)
        for trip in options[i]:
            if trip.mask & used or fuel + trip.fuel > limit:
                continue
            selected.append(trip)
            visit(
                i + 1,
                used | trip.mask,
                fuel + trip.fuel,
                tons + trip.tons,
                margin + trip.margin,
                selected,
            )
            selected.pop()

    visit(0, 0, 0, 0, 0, [])
    return best, {t.booking: t.choice for t in plan}


def certify(p, groups):
    table = {}
    # For each attainable amount of locked cash keep a best verifiable predecessor.
    frontier = {0: (0, ())}
    for wave, group in groups.items():
        table[wave] = {}
        next_frontier = {}
        for mode in ("none", "pilot", "relief"):
            cases = [best_sailing(p, group, mode, name) for name in WEATHER]
            bond, fee = bond_fee(p, group, mode)
            weighted = (
                sum(w * result[0] for w, result in zip(WEIGHTS, cases))
                - sum(WEIGHTS) * fee
            )
            table[wave][mode] = (weighted, cases)
            for spend, (value, path) in frontier.items():
                cost = spend + bond
                if cost > p["openingCash"]:
                    continue
                total = value + weighted
                if cost not in next_frontier or total > next_frontier[cost][0]:
                    next_frontier[cost] = total, path + (mode,)
        frontier = next_frontier
    optimum, path = max(frontier.values(), key=lambda result: result[0])
    return table, optimum, {w: m for w, m in zip(groups, path) if m != "none"}
