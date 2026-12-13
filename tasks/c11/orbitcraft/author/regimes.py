"""Develop held-out routing stresses with different *attainable* service products.

A regional survey needs many ordinary civil images. An overseas return campaign
adds real customer custody clauses to most high-value deliveries. A dossier of
paired acquisitions requests targets for which the actual atlas offers two
distinct planes within the contractual tolerance. All headcounts, attendance
and registry dimensions match across the three regimes.
"""

from dataclasses import replace
from collections import defaultdict
import numpy as np
from .missions import seed
from .history import client_rules


def paired_passes(at, ns, horizon):
    by = defaultdict(list)
    for row in at.image:
        s, city, t, roll, pitch = map(int, row)
        if s >= ns or t < 60 or t > horizon - 600:
            continue
        shell = at.meta["fleet"][s]["shell"]
        plane = at.meta["fleet"][s]["plane"]
        by[city, shell == 2].append((t, s, plane, roll, pitch))
    pairs = []
    for (city, radar), values in by.items():
        values.sort()
        for k, a in enumerate(values):
            for b in values[k + 1 : k + 18]:
                if b[0] - a[0] > 90:
                    break
                if b[2] != a[2]:
                    pairs.append((city, radar, a, b))
    return pairs


def draw(at, group, index, namespace="routing"):
    m = at.draw(namespace, group, index, count=3600, vehicles=220, sites=42)
    m.stage = 5
    rng = np.random.default_rng(seed(namespace + "-service", group, index))
    customers = {
        v: [i for i in range(35) if bool(client_rules(i, 5)[1]) == v]
        for v in (True, False)
    }
    changes = {}
    offers = {}
    if group == "C":
        options = paired_passes(at, len(m.sat), m.horizon)
        if len(options) < 150:
            raise ValueError("insufficient actual paired geometry")
    for j, req in enumerate(m.job):
        row = list(req)
        if group == "B":
            c = int(rng.choice(customers[rng.random() < 0.76]))
            row[1] = c
            row[7] = c % 5
            if client_rules(c, 5)[1]:
                row[2] = 2 * row[2] + 60
        elif group == "C" and rng.random() < 0.57:
            city, radar, a, b = options[int(rng.integers(len(options)))]
            row[0] = city
            row[2] = 2 * row[2] + 120
            row[4] = int(
                rng.integers(max(b[0] + 200, m.horizon * 3 // 4), m.horizon + 1)
            )
            row[5] = 2
            row[6] = int(radar)
            items = []
            for t, s, plane, r, p in (a, b):
                items.append(
                    (
                        0,
                        s,
                        j,
                        t,
                        t + (8 if radar else 5),
                        r,
                        p,
                        r // 8,
                        0,
                        0,
                        0,
                        84 if radar else 30,
                        row[3] * (2 if radar else 1),
                    )
                )
            offers[j] = items
        elif group == "A":
            if rng.random() < 0.86:
                c = int(rng.choice(customers[False]))
                row[1] = c
                row[7] = c % 5
        changes[j] = tuple(row)
    arcs = [a for a in m.arcs if not (a[0] == 0 and a[2] in offers)]
    for group_rows in offers.values():
        arcs.extend(group_rows)
    rng.shuffle(arcs)
    return replace(m, job=[changes[k] for k in range(len(changes))], arcs=arcs)
