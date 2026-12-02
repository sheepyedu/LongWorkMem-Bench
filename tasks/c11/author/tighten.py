"""Validate fresh dual certificates against all constructive witnesses and freeze the best.
Pre-generated cases retain their input hashes. Only certified multipliers may be used.
"""

import argparse, gzip, json, time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from .bounds import relaxation
from .missions import Mission
from ..public.starter.wire import load


def from_wire(p):
    m = load(p)
    return Mission(
        m.horizon,
        m.attendance,
        m.fleet,
        m.stations,
        m.jobs,
        m.arcs,
        m.solar,
        m.closures,
        m.locked,
        m.cancelled,
        m.incident,
        m.prior,
    )


def process(case):
    meta = json.loads((case / "receipt.json").read_bytes())
    phys = from_wire(case / "physical.gz")
    lp = relaxation(phys)
    result = lp.certify(35)
    if result["upper"] < max(meta["reference"]["value"], meta["baseline"]["value"]):
        raise ValueError((case, "dual worse than feasible"))
    old = json.loads((case / "dual.json").read_bytes())
    if result["upper"] <= old["upper"]:
        cert = result
    else:
        cert = old
    import hashlib

    data = json.dumps(cert, separators=(",", ":")).encode()
    meta.update(
        upper=cert["upper"],
        dual_sha=hashlib.sha256(data).hexdigest(),
        bound_method=cert.get("method", "full network relaxation"),
        reference_gap=(cert["upper"] - meta["reference"]["value"]) / cert["upper"],
    )
    (case / "dual.next").write_bytes(data)
    (case / "dual.next").replace(case / "dual.json")
    (case / "receipt.next").write_text(json.dumps(meta, sort_keys=True) + "\n")
    (case / "receipt.next").replace(case / "receipt.json")
    return str(case), meta["reference_gap"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    paths = [
        v.parent
        for v in sorted(a.root.rglob("receipt.json"))
        if (v.parent / "dual.json").exists()
    ]
    with ProcessPoolExecutor(a.workers) as pool:
        for p, g in pool.map(process, paths):
            print(p, round(g, 5), flush=True)
