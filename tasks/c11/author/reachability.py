"""Admissible time-dependent path and maneuver cuts for public-operation selections."""

from bisect import bisect_right
from collections import defaultdict
import math


def readiness(m):
    """Earliest possible landing of an infinitesimal packet in an empty network.
    Relaxes competition, transfer sizes, cooldown, storage and all pointing delays.
    Consequently, a later-than-deadline result proves that a look cannot earn value.
    """
    windows = defaultdict(list)
    for target, a, b in m.closures:
        windows[target].append((a, b))
    locks = {r[0] for r in m.locked}
    impossible = set()
    for i, arc in enumerate(m.arcs):
        kind, s, d, t, end = arc[:5]
        units = [-s - 1]
        if kind == 2:
            units.append(d)
        if kind == 1:
            units.append(-d - 1)
        if (
            t < m.incident
            and i not in locks
            or any(t < b and end > a for unit in units for a, b in windows[unit])
        ):
            impossible.add(i)
    times = [[[] for _ in range(6)] for _ in m.sat]
    values = [[[] for _ in range(6)] for _ in m.sat]

    def query(s, c, t):
        j = bisect_right(times[s][c], -t) - 1
        return values[s][c][j] if j >= 0 else m.horizon + 1

    for i, a in sorted(enumerate(m.arcs), key=lambda r: -r[1][3]):
        kind, s, d, t, end = a[:5]
        if not kind or i in impossible:
            continue
        for k in range(6):
            if (
                kind == 2
                and k
                and not (
                    m.sat[s][1] == 4
                    and m.station[d][1] == k - 1
                    and m.station[d][0] < 34
                )
            ):
                continue
            arrival = end if kind == 2 else query(d, k, end)
            vs = values[s][k]
            if arrival < (vs[-1] if vs else m.horizon + 1):
                times[s][k].append(-t)
                vs.append(arrival)
    return impossible, query


def clique_cuts(m, columns, lp):
    """Maximal-forward cliques of incompatible imaging groups. Every pair in a
    returned clique conflicts in the official verifier, independent of relay choices."""
    groups = defaultdict(lambda: defaultdict(list))
    for i, x in columns.items():
        a = m.arcs[i]
        groups[a[1]][(a[3], a[4], *a[5:8])].append(x)
    for sat, by in groups.items():
        base = m.sat[sat]
        order = sorted(by)
        emitted = set()

        def conflict(u, v):
            if u[0] > v[0]:
                u, v = v, u
            delta = max(abs(a - b) for a, b in zip(u[2:], v[2:]))
            slew = (
                math.ceil(delta / base[7] + math.sqrt(delta / 6000))
                + (4 if base[7] < 8000 else 2)
                if delta
                else 0
            )
            # A third operation cannot bypass the minimum angular travel; the
            # concave settling law satisfies the triangle inequality.
            return v[0] < u[1] + max(slew, base[8] if base[1] == 2 else 0)

        for j, u in enumerate(order):
            clique = [u]
            for k in range(j + 1, len(order)):
                v = order[k]
                if v[0] - u[0] > max(120, base[8] + 15):
                    break
                if all(conflict(w, v) for w in clique):
                    clique.append(v)
            if len({w[0] for w in clique}) < 2:
                continue
            tail = frozenset(clique)
            if tail in emitted:
                continue
            for offset in range(len(clique) - 1):
                emitted.add(frozenset(clique[offset:]))
            lp.constraint([(x, 1) for key in clique for x in by[key]], 1)
