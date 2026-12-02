"""Give public repair drills real, inspectable pre-incident commitments."""

from collections import defaultdict


def handover(m, index):
    ground = defaultdict(list)
    for i, a in enumerate(m.arcs):
        if a[0] == 2:
            ground[a[1]].append((a[3], i))
    for rows in ground.values():
        rows.sort()
    used = set()
    dishes = set()
    served = set()
    flights = []
    for i, a in sorted(enumerate(m.arcs), key=lambda kv: kv[1][3]):
        if a[0] or a[1] in used or a[2] in served or a[3] < 60:
            continue
        sat = m.sat[a[1]]
        job = m.job[a[2]]
        radar = sat[1] == 2
        if (
            job[5] != 1
            or job[8]
            or (not radar and job[6])
            or (radar and not job[6] and not job[9])
        ):
            continue
        for t, k in ground[a[1]]:
            down = m.arcs[k]
            if (
                down[2] in dishes
                or t < a[4] + 90
                or down[4] > job[4]
                or a[12] > down[12]
            ):
                continue
            used.add(a[1])
            dishes.add(down[2])
            served.add(a[2])
            flights.append((i, k))
            break
    if not flights:
        raise ValueError(("No physically supported public pre-incident booking", index))
    pivot = flights[min((len(flights) - 1) // 2, index % max(1, len(flights)))]
    m.incident = (m.arcs[pivot[0]][4] + m.arcs[pivot[1]][3]) // 2
    locks = []
    old = []
    for pos, (look, landing) in enumerate(flights):
        ops = [(look, 0), (landing, 1, look, m.arcs[look][12])]
        old.extend(ops)
        if m.arcs[look][3] >= m.incident and (pos + index) % 3 == 0:
            locks.extend(ops)
        else:
            locks.extend(op for op in ops if m.arcs[op[0]][3] < m.incident)
    m.locked = locks
    m.incumbent = old
    fixed = {op[0] for op in locks}
    m.cloudy = [
        (i,)
        for i, a in enumerate(m.arcs)
        if a[0] == 0
        and i not in fixed
        and a[3] >= m.incident
        and i % 10 < 3
        and m.sat[a[1]][1] != 2
    ]
    return m
