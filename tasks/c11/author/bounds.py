"""Certified time-expanded relaxation with optional validated dual prices.

A feasible plan maps to fractional image choices, six custody commodities, stock
across time cuts and pooled contact flow. Use the deliberately permissive intra-bin
ordering. Price rounding is followed by an integer dual-residual certificate.
"""

from collections import defaultdict
from dataclasses import dataclass
import math
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from .missions import Mission
from .contract import scale


class Relaxation:
    def __init__(self):
        self.obj = []
        self.cap = []
        self.b = []
        self.row = []
        self.col = []
        self.data = []

    def variable(self, reward=0, cap=1):
        self.obj.append(reward)
        self.cap.append(cap)
        return len(self.cap) - 1

    def constraint(self, terms, bound):
        r = len(self.b)
        self.b.append(bound)
        for i, n in terms:
            if n:
                self.row.append(r)
                self.col.append(i)
                self.data.append(n)

    def certify(self, seconds=90):
        a = coo_matrix(
            (self.data, (self.row, self.col)),
            shape=(len(self.b), len(self.obj)),
            dtype=np.int64,
        ).tocsr()
        c = np.asarray(self.obj, dtype=np.int64)
        caps = np.asarray(self.cap, dtype=np.int64)
        # Always compute a valid dual for the temporal/attitude projection first.
        # Multipliers of the omitted rows are zero in the full network certificate.
        core = getattr(self, "core", len(self.b))
        selected = np.r_[
            0:core,
            getattr(self, "coupling_start", core) : getattr(self, "coupling_end", core),
        ].astype(int)
        prefix = a[selected]
        ids = np.unique(np.concatenate((prefix.indices, np.flatnonzero(c))))
        cols = prefix[:, ids]
        opt = linprog(
            -c[ids],
            A_ub=cols,
            b_ub=np.asarray(self.b)[selected],
            bounds=np.column_stack((np.zeros(len(ids)), caps[ids])),
            method="highs",
        )
        if not opt.success:
            raise RuntimeError(f"Projected LP did not solve: {opt.message}")
        shadow = np.zeros(len(self.b))
        shadow[selected] = -opt.ineqlin.marginals
        value = -opt.fun
        method = "temporal clique and admissible relay-path projection"
        full = linprog(
            -c,
            A_ub=a,
            b_ub=self.b,
            bounds=np.column_stack((np.zeros(len(caps)), caps)),
            method="highs",
            options=dict(time_limit=min(seconds, 20)),
        )
        if full.success:
            shadow = -full.ineqlin.marginals
            value = -full.fun
            method = "full time-expanded custody, station and attitude relaxation"
        unit = 100000
        prices = np.rint(np.maximum(0.0, shadow) * unit).astype(np.int64)
        residual = np.maximum(0, c * unit - a.T @ prices)
        numerator = sum(int(v) * int(p) for v, p in zip(self.b, prices)) + sum(
            int(v) * int(p) for v, p in zip(caps, residual)
        )
        return dict(
            upper=numerator // unit,
            lp=value,
            method=method,
            scale=unit,
            numerator=numerator,
            variables=len(c),
            cuts=a.shape[0],
            dual=[[i, int(p)] for i, p in enumerate(prices) if p],
        )


def relaxation(m: Mission, bucket=900, *, tight=True):
    lp = Relaxation()
    jobs = [lp.variable(j[2]) for j in m.job]
    byjob = defaultdict(list)
    bad = {r[0] for r in m.cloudy}
    from .reachability import readiness, clique_cuts

    excluded, earliest = readiness(m) if tight else (set(), None)
    target_hits = defaultdict(list)
    columns = {}
    closed = defaultdict(list)
    for entity, lo, hi in m.closures:
        closed[entity].append((lo, hi))
    fixed = {row[0] for row in m.locked}
    for i, a in enumerate(m.arcs):
        kind, s, j, t, end, *_ = a
        if kind or t < m.incident and i not in fixed:
            continue
        rec = m.job[j]
        radar = m.sat[s][1] == 2
        if (
            i in bad
            and not radar
            or end > rec[4]
            or (rec[6] == 1 and not radar)
            or (rec[6] == 0 and radar and not rec[9])
        ):
            continue
        if tight and (
            i in excluded or earliest(s, rec[7] + 1 if rec[8] else 0, end) > rec[4]
        ):
            continue
        target_hits[j].append((i, t, m.sat[s][2]))
    # Remove images that could never be part of a compliant look pair.
    viable = set()
    for j, options in target_hits.items():
        for i, t, plane in options:
            if m.job[j][5] == 1 or any(
                abs(t - v) <= 90 and plane != p for _, v, p in options
            ):
                viable.add(i)
    buckets = (m.horizon + bucket - 1) // bucket
    flow = defaultdict(list)
    occupied = defaultdict(list)
    instant = defaultdict(list)
    for i in sorted(viable):
        a = m.arcs[i]
        s, j, t, end = a[1:5]
        x = lp.variable()
        byjob[j].append((x, -1))
        columns[i] = x
        rec = m.job[j]
        commodity = 1 + rec[7] if rec[8] else 0
        flow[s, t // bucket, commodity].append((x, -a[-1]))
        occupied[s, t // bucket].append((x, min(end, (t // bucket + 1) * bucket) - t))
        if (end - 1) // bucket > t // bucket:
            occupied[s, (end - 1) // bucket].append(
                (x, end - (end - 1) // bucket * bucket)
            )
        instant[s, t].append((x, 1))
    for j, rec in enumerate(m.job):
        lp.constraint([(jobs[j], rec[5]), *byjob[j]], 0)
    for terms in instant.values():
        if len(terms) > 1:
            lp.constraint(terms, 1)
    if tight:
        clique_cuts(m, columns, lp)
    for (s, k), terms in occupied.items():
        lp.constraint(terms, min(bucket, m.horizon - k * bucket))
    lp.core = len(lp.b)
    lp.exposures = columns
    # Pool transfers only within identical endpoint/time buckets; a legal plan
    # induces such a pooled flow even when packets were split across links.
    pools = defaultdict(lambda: [0, 0])
    for a in m.arcs:
        kind, s, d, t, end = a[:5]
        if not kind:
            continue
        if kind == 2 and any(t < b and end > l for l, b in closed[d]):
            continue
        cap = pools[kind, s, d, t // bucket]
        cap[0] += a[-1]
        cap[1] = max(cap[1], math.ceil(a[-1] / (end - t)))
    landed = defaultdict(list)
    antenna = defaultdict(list)
    for (kind, s, d, k), (amount, rate) in pools.items():
        terms = []
        for c in range(6):
            if (
                kind == 2
                and c
                and (
                    m.sat[s][1] != 4
                    or m.station[d][1] != c - 1
                    or m.station[d][0] >= 34
                )
            ):
                continue
            v = lp.variable(cap=amount)
            terms.append((v, 1))
            flow[s, k, c].append((v, 1))
            if kind == 1:
                flow[d, k, c].append((v, -1))
            else:
                landed[c, k].append((v, -1))
                antenna[d, k].append((v, rate))
        lp.constraint(terms, amount)
    # Bucket capacity cut. Permitting one straddling transmission per dish
    # on each boundary over-relaxes its true 45-second reacquisition requirement.
    for (d, k), vs in antenna.items():
        rate = max(n for _, n in vs)
        lp.constraint([(v, 1) for v, _ in vs], (bucket + 20) * m.station[d][2] * rate)
    for s, sat in enumerate(m.sat):
        prev = {}
        for k in range(buckets):
            future = {}
            for c in range(6):
                terms = flow[s, k, c]
                # Preserve a commodity through an empty local window.
                if not terms and c not in prev:
                    continue
                stock = lp.variable(cap=sat[6])
                future[c] = stock
                prevterm = [(prev[c], -1)] if c in prev else []
                lp.constraint([*terms, (stock, 1), *prevterm], 0)
            if future:
                lp.constraint([(v, 1) for v in future.values()], sat[6])
            prev = future
    for c in range(6):
        terms = []
        upto = []
        for k in range(buckets):
            terms.extend(landed[c, k])
            upto.extend(
                (jobs[j], rec[3] * rec[5])
                for j, rec in enumerate(m.job)
                if (1 + rec[7] if rec[8] else 0) == c and (rec[4] - 1) // bucket == k
            )
            if upto:
                lp.constraint([*upto, *terms], 0)
    from .orbit_cuts import strengthen

    lp.coupling_start = len(lp.b)
    strengthen(lp, m, jobs, columns)
    return lp
