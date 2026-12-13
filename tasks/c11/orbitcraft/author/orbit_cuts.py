"""Valid orbit-resource and cross-plane pair inequalities for the private LP.

Each completed stereo request chooses one actually delivered cross-plane pair.
Pair activation consumes one unit of each exposure column. Each selected image
consumes its whole active energy in addition to housekeeping. Dropping slews and
other operations and allowing a full battery at internal boundaries only enlarges
the feasible set.
"""

from collections import defaultdict
from bisect import bisect_left, bisect_right
from itertools import combinations


def strengthen(lp, m, jobs, columns):
    by_job = defaultdict(list)
    by_sat = defaultdict(list)
    for i, x in columns.items():
        r = m.arcs[i]
        by_sat[r[1]].append((r[3], r[4], r[11], x))
        if m.job[r[2]][5] == 2:
            by_job[r[2]].append((r[3], m.sat[r[1]][2], x))
    for j, choices in by_job.items():
        pairs = []
        at = defaultdict(list)
        for (a, plane, x), (b, other, y) in combinations(choices, 2):
            if plane == other or abs(a - b) > 90:
                continue
            use = lp.variable()
            pairs.append((use, -1))
            at[x].append((use, 1))
            at[y].append((use, 1))
        lp.constraint([(jobs[j], 1), *pairs], 0)
        for x, ys in at.items():
            lp.constraint([*ys, (x, -1)], 0)
    lp.coupling_end = len(lp.b)
    changes = defaultdict(list)
    for s, t, level in m.solar:
        if t < m.horizon:
            changes[s].append((t, level))
    for s, looks in by_sat.items():
        sat = m.sat[s]
        sky = sorted(changes[s])
        dark = [
            i
            for i, (t, l) in enumerate(sky)
            if l == 0 and (i == 0 or sky[i - 1][1] > 0)
        ]
        bounds = [0, *[sky[i][0] for i in dark if sky[i][0] > 0], m.horizon]
        looks.sort()
        starts = [a for a, _, _, _ in looks]

        def available(lo, hi):
            generation = sum(
                level
                * 4
                * max(
                    0,
                    min(hi, sky[k + 1][0] if k + 1 < len(sky) else m.horizon)
                    - max(lo, t),
                )
                for k, (t, level) in enumerate(sky)
                if t < hi
            )
            return (
                (sat[4] if lo == 0 else sat[3]) - sat[5] + generation - 12 * (hi - lo)
            )

        def add(lo, hi):
            segment = looks[bisect_left(starts, lo - 8) : bisect_left(starts, hi)]
            terms = [
                (x, p * max(0, min(b, hi) - max(a, lo)))
                for a, b, p, x in segment
                if b > lo
            ]
            if terms:
                lp.constraint(terms, available(lo, hi))

        for i, (lo, hi) in enumerate(zip(bounds, bounds[1:])):
            add(lo, hi)
            if lo:
                add(0, hi)
        for i in dark:
            end = next((t for t, level in sky[i + 1 :] if level > 0), m.horizon)
            add(sky[i][0], end)
