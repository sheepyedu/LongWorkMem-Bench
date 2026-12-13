"""Verify an upper bound using exact integers, independent of the optimizer.

A certificate is accepted only against the frozen input, cut order and column
bounds. A false claim or an out-of-range multiplier fails closed. The LP solver
is needed to *find* prices, never to check the inequality.
"""

import hashlib
import math
from collections import defaultdict
from pathlib import Path
import gzip
import json
from .reachability import readiness
from .wire_conversion import from_wire


def dual_total(lp, cert):
    scale = cert["scale"]
    if (
        type(scale) is not int
        or scale < 1
        or len(lp.b) != cert["cuts"]
        or len(lp.cap) != cert["variables"]
    ):
        raise ValueError("Certificate dimensions or price scale differ")
    prices = {}
    for i, p in cert["dual"]:
        if (
            type(i) is not int
            or type(p) is not int
            or not 0 <= i < len(lp.b)
            or p <= 0
            or i in prices
        ):
            raise ValueError("Invalid or duplicate dual price")
        prices[i] = p
    residual = [int(x) * scale for x in lp.obj]
    for row, column, coefficient in zip(lp.row, lp.col, lp.data):
        if row in prices:
            residual[column] -= prices[row] * int(coefficient)
    num = sum(int(lp.b[i]) * price for i, price in prices.items())
    num += sum(max(0, v) * int(ub) for v, ub in zip(residual, lp.cap))
    if num != cert["numerator"] or num // scale != cert["upper"]:
        raise ValueError("Dual arithmetic differs")
    return num // scale


def opportunity_counts(m):
    """An individual optimistic *opportunity*, not a claim of simultaneous attainability."""
    barred, earliest = readiness(m)
    clouds = {r[0] for r in m.cloudy}
    shots = defaultdict(list)
    for i, a in enumerate(m.arcs):
        if i in barred or a[0] != 0:
            continue
        s, j = a[1:3]
        job = m.job[j]
        radar = m.sat[s][1] == 2
        if (not radar and (i in clouds or job[6])) or (
            radar and not job[6] and not job[9]
        ):
            continue
        if earliest(s, job[7] + 1 if job[8] else 0, a[4]) > job[4]:
            continue
        shots[j].append((a[3], m.sat[s][2]))
    counts = dict(stereo=0, relay=0, priority_relay_ids=[])
    for j, options in shots.items():
        if m.job[j][5] == 2:
            if not any(
                pl != other and abs(t - v) <= 90
                for t, pl in options
                for v, other in options
            ):
                continue
            counts["stereo"] += 1
        if m.job[j][8] and m.job[j][2] >= 400:
            counts["relay"] += 1
            counts["priority_relay_ids"].append(j)
    return counts


def freeze(case):
    from .bounds import relaxation

    case = Path(case)
    meta = json.loads((case / "receipt.json").read_bytes())
    m = from_wire(case / "physical.gz")
    lp = relaxation(m)
    old = json.loads((case / "dual.json").read_bytes())
    # Existing full-network certificates have zero multipliers for newly
    # appended energy and pair rows, and zero objective on each new pair column.
    # Independent integer replay must still reproduce their exact numerator.
    if old["cuts"] <= len(lp.b) and old["variables"] <= len(lp.obj):
        old = {**old, "cuts": len(lp.b), "variables": len(lp.obj)}
    try:
        upper = dual_total(lp, old)
        cert = old
    except ValueError:
        cert = lp.certify(20)
        upper = dual_total(lp, cert)
    if not meta["baseline"]["value"] < meta["reference"]["value"] < upper:
        raise ValueError((case, "anchors do not separate"))
    data = json.dumps(cert, separators=(",", ":")).encode()
    (case / "dual.checked").write_bytes(data)
    (case / "dual.checked").replace(case / "dual.json")
    meta.update(
        upper=upper,
        dual_sha=hashlib.sha256(data).hexdigest(),
        bound_method=cert.get("method", "certified network relaxation"),
        reference_gap=(upper - meta["reference"]["value"]) / upper,
        certificate_edition="network-energy-pairs-2.0",
        proof="integer-rounded-dual-replayed",
    )
    if meta["namespace"] == "blind" and meta["group"] in ("E", "F"):
        counts = opportunity_counts(m)
        if (
            counts["stereo"] <= 0
            or counts["relay"] <= 0
            or meta["reference"]["stereo"] > counts["stereo"]
        ):
            raise ValueError((case, "conversion denominator differs", counts))
        (case / "opportunities.json").write_text(json.dumps(counts) + "\n")
    (case / "receipt.checked").write_text(json.dumps(meta, sort_keys=True) + "\n")
    (case / "receipt.checked").replace(case / "receipt.json")
    return str(case), meta["reference_gap"], meta["bound_method"]


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ProcessPoolExecutor

    p = argparse.ArgumentParser()
    p.add_argument("vault", type=Path)
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    from .calibrate import jobs

    cases = [a.vault / ns / g / f"{i:03}" for ns, g, i in jobs()]
    with ProcessPoolExecutor(a.workers) as pool:
        for row in pool.map(freeze, cases):
            print(*row, flush=True)
