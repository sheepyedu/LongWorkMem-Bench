"""Two-attendance 120-vehicle screening core with an explicitly retired A service.

This reduced *development calibration* does not substitute for the full official
mission. Both generations use the same 84 optical craft and 36 relay spacecraft.
Keep twenty physical sites including public and commercial service in all regions.
"""

import argparse, json, gzip
from dataclasses import replace
from pathlib import Path
import subprocess, tempfile
from .missions import Atlas
from .contract import LIMITS
from .calibrate import solve
from .bounds import relaxation
from .certificates import dual_total


def core(astro, group, index):
    stage = {"A": 1, "B": 2}[group]
    m = astro.draw(
        "engineering-pilot", group, index, count=1200, vehicles=240, sites=42
    )
    sat = {r[0]: i for i, r in enumerate(r for r in m.sat if r[1] in (1, 4))}
    ordered = sorted(m.station, key=lambda r: (r[0] % 5, r[0]))
    selected = [
        r[0]
        for net in range(5)
        for r in [r for r in ordered if r[1] == net and r[0] < 34][:3]
    ]
    selected += [
        next(r[0] for r in m.station if r[1] == net and r[0] >= 34) for net in range(5)
    ]
    sites = {v: i for i, v in enumerate(selected)}
    fs = [r for r in m.sat if r[0] in sat]
    gs = [m.station[i] for i in selected]
    arcs = []
    for k, s, d, *tail in m.arcs:
        if s not in sat or k == 1 and d not in sat or k == 2 and d not in sites:
            continue
        arcs.append((k, sat[s], d if k == 0 else sat[d] if k == 1 else sites[d], *tail))
    jobs = [(*j[:5], 1, 0, *j[7:]) for j in m.job]
    return replace(
        m,
        sat=fs,
        station=gs,
        arcs=arcs,
        job=jobs,
        solar=[(sat[s], t, l) for s, t, l in m.solar if s in sat],
        stage=stage,
    )


def run(root, bins, output):
    a = Atlas(root)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    if not set(a.reg.batch) & {
        x["id"] for x in a.meta["fleet"] if x["shell"] in (1, 4)
    }:
        raise ValueError("no affected craft")
    for group in "AB":
        for i in range(10):
            m = core(a, group, i)
            phys = a.effective(m)
            case = output / group / f"{i:03}"
            case.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as tmp:
                w = Path(tmp)
                n = w / "nominal"
                p = w / "actual"
                m.write(n)
                phys.write(p)
                if (
                    len(m.sat) != 120
                    or len(m.station) != 20
                    or {r[1] for r in m.sat} != {1, 4}
                ):
                    raise ValueError("pilot dimensions")
                greedy = solve(bins / "dispatch", "greedy", n, p, bins / "verify", w)
                ref = solve(bins / "dispatch", "adaptive", n, p, bins / "verify", w)
                lp = relaxation(phys)
                cert = lp.certify(4)
                ceiling = dual_total(lp, cert)
                if not greedy["value"] < ref["value"] <= ceiling:
                    raise ValueError((group, i, greedy, ref, ceiling))
                for src, name in [(n, "mission"), (p, "physical")]:
                    (case / (name + ".gz")).write_bytes(
                        gzip.compress(src.read_bytes(), mtime=0)
                    )
                row = dict(
                    group=group,
                    case=i,
                    vehicles=len(m.sat),
                    sites=len(m.station),
                    jobs=len(m.job),
                    arcs=len(m.arcs),
                    greedy=greedy["value"],
                    reference=ref["value"],
                    upper=ceiling,
                    restricted_deliveries=ref["relay"],
                    constrained=sum(r[5] > r[3] * 12 // 100 for r in phys.sat),
                )
                (case / "receipt.json").write_text(json.dumps(row) + "\n")
                rows.append(row)
                print(group, i, row["reference"], flush=True)
    if not any(row["restricted_deliveries"] for row in rows if row["group"] == "B"):
        raise ValueError("custody route never used")
    (output / "completed.json").write_text(
        json.dumps(
            dict(
                cases=rows,
                open_at_start=["A"],
                open_after_transition=["B"],
                retired=["A"],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("root", "bins", "output"):
        p.add_argument(k, type=Path)
    run(**vars(p.parse_args()))
