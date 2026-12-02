"""Determine which qualified orders the submitted schedule actually tries to deliver.

Record planned, complete ground arrivals independently of the disputed field
directive. This prevents an unchanged illegal dispatch from appearing responsive
merely because it is rejected by one of its referees.
"""

from collections import Counter, defaultdict
from .plan_identity import operations


def reported_deliveries(m, data):
    try:
        planned = operations(data or b"")
    except ValueError:
        return None
    landed = Counter()
    for idx, cargo in planned.items():
        if idx >= len(m.arcs) or any(k >= len(m.arcs) for k, _ in cargo):
            return None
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
    delivered = set()
    stereo = defaultdict(list)
    for lot, units in landed.items():
        arc = m.arcs[lot]
        if units != arc[12]:
            continue
        job = arc[2]
        if m.jobs[job][5] == 1:
            delivered.add(job)
        else:
            stereo[job].append((arc[3], m.fleet[arc[1]][2]))
    for job, looks in stereo.items():
        looks.sort()
        if any(
            b - a <= 90 and plane != other
            for (a, plane), (b, other) in zip(looks, looks[1:])
        ):
            delivered.add(job)
    return delivered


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
