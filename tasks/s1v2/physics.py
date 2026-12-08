"""Deterministic physical rules; no scenario or answer keys."""
from copy import deepcopy
DESK_RING = ["North", "East", "South", "West"]
CLERK_RING = ["Pine", "Cypress", "Fir", "Elm", "Willow", "Locust", "Peach", "Apricot"]

def allocate(paper, priority, board, quarantine=(), *, ignore_capacity=False):
    stock = {r["lot_id"]: r["available"] for r in board["lots"] if r["lot_id"] not in set(board["quarantined"]) | set(quarantine)}
    caps = deepcopy(board["capacities"])
    orders, shortages, diversions = {}, [], []
    for team in sorted(paper, key=lambda t: tuple(priority[t])):
        values = list(paper[team])
        kit = values[0]
        candidates = sorted(l for l, n in stock.items() if l.startswith(kit+"-") and n > 0)
        if not candidates:
            kit = {"P4": "P1", "F4": "F1"}.get(kit, kit)
            candidates = sorted(l for l, n in stock.items() if l.startswith(kit+"-") and n > 0)
            shortages.append(team)
        if not candidates:
            raise ValueError("No legal substitute stock for " + team)
        lot = candidates[0]
        stock[lot] -= 1
        values[0] = kit
        for idx, field, ring in ((2, "badge_clerk", CLERK_RING), (3, "handoff_desk", DESK_RING)):
            if ignore_capacity:
                continue
            start = ring.index(values[idx])
            candidates = [ring[(start+j) % len(ring)] for j in range(len(ring)) if caps[field][ring[(start+j) % len(ring)]] > 0]
            if not candidates:
                raise ValueError("Infeasible duty capacity")
            if candidates[0] != values[idx]:
                diversions.append([team, field])
            values[idx] = candidates[0]
            caps[field][values[idx]] -= 1
        orders[team] = values + [lot]
    return orders, dict(shortages=shortages, diversions=diversions)

def priority_key(team, approvals, shift, rule=None):
    rule = rule or dict(priority="phase,season,baseline" if shift >= 6 else "season,phase,baseline",
                        tie="newest,team" if shift >= 6 else "oldest,team")
    classes = rule["priority"].split(",")
    ranked = []
    for a in approvals:
        cls = classes.index("season" if a["scope"] == "all season" else "phase")
        ranked.append((cls, -a["order"] if rule["tie"] == "newest,team" else a["order"], int(team)))
    return min(ranked) if ranked else (classes.index("baseline"), 0, int(team))
