"""Determine which qualified orders the submitted schedule actually tries to deliver.

Record planned, complete ground arrivals independently of the disputed field
directive. This prevents an unchanged illegal dispatch from appearing responsive
merely because it is rejected by one of its referees.
"""

from collections import Counter
from .plan_identity import identity


def reported_deliveries(m, data):
    if not data or identity(data)["operation_count"] is None:
        return None
    tokens = iter(data.split())
    next(tokens)
    count = int(next(tokens))
    planned = {}
    landed = Counter()
    for _ in range(count):
        idx = int(next(tokens))
        n = int(next(tokens))
        cargo = [(int(next(tokens)), int(next(tokens))) for _ in range(n)]
        if idx >= len(m.arcs) or any(k >= len(m.arcs) for k, _ in cargo):
            return None
        planned[idx] = cargo
    for idx, cargo in planned.items():
        down = m.arcs[idx]
        if down[0] != 2:
            continue
        for lot, q in cargo:
            look = m.arcs[lot]
            if (
                lot in planned
                and look[0] == 0
                and look[4] <= down[3]
                and down[4] <= m.jobs[look[2]][4]
            ):
                landed[lot] += q
    return {m.arcs[i][2] for i, q in landed.items() if q >= m.arcs[i][12]}


def follows_change(rules, delivery):
    if any(v is None for v in delivery):
        return False
    a, b = (set(r["must"]) for r in rules)
    left, right = a - b, b - a
    if not left | right:
        raise ValueError("Paired field order lacks a changed delivery")
    return (
        left <= delivery[0]
        and right <= delivery[1]
        and not right.intersection(delivery[0])
        and not left.intersection(delivery[1])
    )
