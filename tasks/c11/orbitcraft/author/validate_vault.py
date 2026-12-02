"""Verify the frozen calendar, input hashes, real resource anchors and attainable lower witnesses."""

import argparse, gzip, hashlib, json, statistics, subprocess, tempfile
from pathlib import Path
from .calibrate import jobs
from .contract import REQUESTS, FLEET
from .anchors import metadata
from .certificates import dual_total
from .wire_conversion import from_wire
from .bounds import relaxation


def validate(c, checker):
    meta = metadata(c)
    g = meta["group"]
    ns = meta["namespace"]
    idx = "ABCDEF".index(g)
    expected = (
        (3600, 220, 42, 5)
        if ns == "routing"
        else (
            REQUESTS[idx] + (240 if g == "D" else 0),
            FLEET[idx],
            36 if g == "A" else 42,
            min(idx + 1, 5),
        )
    )
    nraw = gzip.decompress((c / "mission.gz").read_bytes())
    araw = gzip.decompress((c / "physical.gz").read_bytes())
    for field, raw in (("nominal_sha", nraw), ("physical_sha", araw)):
        if hashlib.sha256(raw).hexdigest() != meta[field]:
            raise ValueError((c, field))
    if (
        meta["requests"],
        meta["spacecraft"],
        meta["sites"],
        meta["stage"],
    ) != expected or (g == "F" and meta["arcs"] < 140000):
        raise ValueError((c, "capacity"))
    if meta["certificate_edition"] != "network-energy-pairs-2.0":
        raise ValueError((c, "wrong LP edition"))
    if hashlib.sha256((c / "dual.json").read_bytes()).hexdigest() != meta["dual_sha"]:
        raise ValueError((c, "certificate digest"))
    physical = from_wire(c / "physical.gz")
    law = relaxation(physical)
    ceiling = dual_total(law, json.loads((c / "dual.json").read_bytes()))
    if ceiling != meta["upper"]:
        raise ValueError((c, "inconsistent dual table"))
    if g == "D":
        locked = {r[0] for r in physical.locked}
        eligible = sum(
            a[0] == 0
            and a[2] < 3600
            and a[3] >= physical.incident
            and i not in locked
            and physical.sat[a[1]][1] != 2
            for i, a in enumerate(physical.arcs)
        )
        if (
            not physical.incumbent
            or not physical.locked
            or len(physical.cloudy) != round(eligible * 0.30)
        ):
            raise ValueError((c, "forecast change"))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        actual = folder / "physical"
        actual.write_bytes(araw)
        rows = {}
        for label in ("baseline", "reference"):
            data = gzip.decompress((c / (label + ".linux.plan.gz")).read_bytes())
            plan = folder / label
            plan.write_bytes(data)
            status = json.loads(subprocess.check_output([checker, actual, plan]))
            if (
                not status["valid"]
                or meta[label]["plan_sha"] != hashlib.sha256(data).hexdigest()
                or status["value"] != meta[label]["value"]
                or meta[label]["elapsed_ms"] > meta["budget_ms"]
            ):
                raise ValueError((c, label, "Linux anchor differs"))
            rows[label] = status["value"]
        low = rows["reference"]
        if (c / "long.plan.gz").exists():
            f = folder / "long"
            f.write_bytes(gzip.decompress((c / "long.plan.gz").read_bytes()))
            got = json.loads(subprocess.check_output([checker, actual, f]))
            if not got["valid"]:
                raise ValueError((c, "invalid long witness"))
            low = max(low, got["value"])
        gap = 1 - low / ceiling
        if (
            not 0 <= rows["baseline"] < rows["reference"] < ceiling
            or not 0 <= gap <= 0.08
        ):
            raise ValueError((c, "anchor or tightness", gap))
    return dict(
        case="/".join(c.parts[-3:]),
        upper=ceiling,
        lower=low,
        gap=gap,
        reference=rows["reference"],
        greedy=rows["baseline"],
        normal_latency_ms=meta["reference"]["elapsed_ms"],
        jobs=meta["requests"],
        arcs=meta["arcs"],
        nominal_sha=meta["nominal_sha"],
    )


def unit(arg):
    return validate(*arg)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    p = argparse.ArgumentParser()
    for k in ("vault", "checker", "output"):
        p.add_argument(k, type=Path)
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    cases = [a.vault / ns / g / f"{i:03}" for ns, g, i in jobs()]
    rows = []
    errors = []
    with ProcessPoolExecutor(a.workers) as pool:
        fs = [(c, pool.submit(unit, (c, a.checker))) for c in cases]
        for c, f in fs:
            try:
                out = f.result()
                rows.append(out)
                print(out["case"], round(out["gap"], 5), flush=True)
            except Exception as e:
                errors.append([str(c), str(e)])
                print("FAILED", c, str(e), flush=True)
    if errors:
        raise ValueError(errors)
    if len(set(x["nominal_sha"] for x in rows)) != len(cases):
        raise ValueError("Overlapping validation and final populations")
    a.output.write_text(json.dumps(rows, indent=2) + "\n")
