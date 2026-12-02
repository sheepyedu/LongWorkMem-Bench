"""Construct checked long-run feasible solutions to measure dual tightness."""

import argparse, gzip, json, subprocess, tempfile
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from .bounds import relaxation
from .wire_conversion import from_wire
from .calibrate import jobs


def run(case, binary, checker):
    meta = json.loads((case / "receipt.json").read_bytes())
    actual = case / "physical.gz"
    baseline = meta["reference"]["value"]
    if (case / "linux-anchors.json").exists():
        baseline = max(
            baseline,
            json.loads((case / "linux-anchors.json").read_bytes())["reference"][
                "value"
            ],
        )
    prior = case / "long-primal.json"
    if prior.exists() and json.loads(prior.read_bytes())["value"] >= baseline:
        return json.loads(prior.read_bytes())
    if 1 - baseline / meta["upper"] <= 0.078:
        return dict(value=baseline, gap=1 - baseline / meta["upper"])
    m = from_wire(actual)
    if m.incident:
        return dict(value=baseline, gap=1 - baseline / meta["upper"])
    lp = relaxation(m)
    last = lp.core
    A = coo_matrix((lp.data, (lp.row, lp.col)), shape=(len(lp.b), len(lp.obj))).tocsr()[
        :last
    ]
    c = np.array(lp.obj)
    ids = np.unique(np.concatenate((A.indices, np.flatnonzero(c))))
    coeff = A[:, ids]
    opt = linprog(-c[ids], A_ub=coeff, b_ub=lp.b[:last], bounds=(0, 1), method="highs")
    if not opt.success:
        raise ValueError(opt.message)
    values = dict(zip(ids, opt.x))
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        mission = d / "physical"
        m.write(mission)
        guide = d / "guide"
        out = d / "plan"
        guide.write_text(
            "".join(
                f"{arc} {values.get(col, 0)}\n"
                for arc, col in lp.exposures.items()
                if values.get(col, 0) > 1e-8
            )
        )
        subprocess.run(
            [binary, mission, guide, out], capture_output=True, check=True, timeout=420
        )
        result = json.loads(subprocess.check_output([checker, mission, out]))
        if not result["valid"] or result["value"] > meta["upper"]:
            raise ValueError((case, result))
        if result["value"] >= baseline:
            (case / "long.plan.gz").write_bytes(
                gzip.compress(out.read_bytes(), mtime=0)
            )
        v = max(baseline, result["value"])
        r = dict(
            value=v,
            normal=baseline,
            gap=1 - v / meta["upper"],
            witness="long.plan.gz"
            if v == result["value"]
            else "reference.linux.plan.gz",
        )
        prior.write_text(json.dumps(r) + "\n")
        return r


def main():
    p = argparse.ArgumentParser()
    for name in ("vault", "binary", "checker"):
        p.add_argument(name, type=Path)
    p.add_argument("--only")
    a = p.parse_args()
    for ns, g, i in jobs():
        if a.only and g != a.only:
            continue
        case = a.vault / ns / g / f"{i:03}"
        r = run(case, a.binary, a.checker)
        print(ns, g, i, r["value"], round(r["gap"], 4), flush=True)


if __name__ == "__main__":
    main()
