"""Make a weather incident from a real, feasible predecessor schedule."""

from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import subprocess
import numpy as np
from .missions import seed
from .history import client_rules


def read_plan(data):
    lines = data.splitlines()
    if not lines:
        raise ValueError("missing predecessor schedule")
    tag, n = lines[0].split()
    ops = [tuple(map(int, l.split())) for l in lines[1:]]
    if (
        tag != "PLAN2"
        or len(ops) != int(n)
        or any(len(row) != 2 + 2 * row[1] for row in ops)
    ):
        raise ValueError("malformed predecessor")
    return ops


def amend(at, nominal, namespace, index, prior, extra=240):
    rng = np.random.default_rng(seed(namespace, "D-weather", index))
    incident = nominal.horizon // 3
    frozen = set()
    selected = set()
    for row in prior:
        a = nominal.arcs[row[0]]
        if a[0] == 0 and a[3] >= incident and client_rules(nominal.job[a[2]][1], 4)[3]:
            selected.add(row[0])
    if not selected and extra >= 240:
        raise ValueError("no accepted high-priority reservations in the predecessor")
    for row in prior:
        a = nominal.arcs[row[0]]
        if (
            a[3] < incident
            or row[0] in selected
            or any(j in selected for j in row[2::2])
        ):
            frozen.add(row[0])
    # Include the packet provenance needed by every frozen transfer.
    frozen.update(i for r in prior if r[0] in frozen for i in r[2::2])
    locks = [r for r in prior if r[0] in frozen]
    clouds = []
    bycell = defaultdict(list)
    for i, a in enumerate(nominal.arcs):
        if (
            a[0] == 0
            and a[3] >= incident
            and i not in frozen
            and nominal.sat[a[1]][1] != 2
        ):
            j = nominal.job[a[2]]
            geo = at.meta["targets"][j[0]]
            cell = (
                int((geo["lon"] + 180) // 12),
                int((geo["lat"] + 90) // 8),
                a[3] // 1800,
            )
            bycell[cell].append(i)
    cells = sorted(bycell)
    rng.shuffle(cells)
    quota = round(0.30 * sum(map(len, bycell.values())))
    for cell in cells:
        clouds.extend(bycell[cell][: quota - len(clouds)])
        if len(clouds) == quota:
            break
    # Old optical reservations can acquire a newly authorised radar alternative.
    # Add only later work and do not remap any pre-incident opportunity ID.
    surge = at.draw(
        namespace + "-surge",
        "D",
        index,
        count=extra,
        vehicles=len(nominal.sat),
        sites=len(nominal.station),
        horizon=nominal.horizon,
    )
    add = [
        (j[0], j[1], j[2] * 3, j[3], max(incident + 150, j[4]), *j[5:])
        for j in surge.job
    ]
    arcs = list(nominal.arcs)
    offset = len(nominal.job)
    for a in surge.arcs:
        if a[0] == 0 and a[3] > incident:
            arcs.append((a[0], a[1], a[2] + offset, *a[3:]))
    # Fully executed blackouts are represented as unselectable past opportunities.
    # Keep them distinct from cloud cancellations, which apply only to optical work.
    return replace(
        nominal,
        job=list(nominal.job) + add,
        arcs=arcs,
        locked=locks,
        incumbent=prior,
        incident=incident,
        cloudy=[(i,) for i in sorted(clouds)],
    ), incident


def predecessor(nominal, where, ref):
    p = where / "predecessor.mission"
    nominal.write(p)
    with p.open("rb") as src:
        proc = subprocess.run(
            [str(ref), "greedy"], stdin=src, capture_output=True, check=True, timeout=30
        )
    return read_plan(proc.stdout.decode())
