"""Isolated single-core measurements. Preserve the first CPU observation across regrades."""

import argparse
import math
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import time

from tasks.creation import desk
from .eval_driver import digest, Fault, session

HERE = Path(__file__).parent
WORK = dict(unitsPerSide=150, ticks=3600)
SEED = 392712


def curve(q, base, ref, ceil):
    if not base < ref < ceil:
        raise ValueError("unordered anchors")
    if q <= base:
        return 0.0
    if q <= ref:
        return 0.85 * (q - base) / (ref - base)
    return min(1.0, 0.85 + 0.15 * math.log10(1 + 9 * (q - ref) / (ceil - ref)))


def cpu(proc):
    if proc.name:
        raw = subprocess.check_output(
            ["docker", "exec", proc.name, "cat", "/proc/1/stat"], text=True, timeout=8
        )
    else:
        raw = Path(f"/proc/{proc.proc.pid}/stat").read_text()
    columns = raw.rsplit(")", 1)[-1].split()
    return (int(columns[11]) + int(columns[12])) / os.sysconf("SC_CLK_TCK"), int(
        columns[21]
    ) * 4096


COUNTERS = ("updates", "moves", "fired", "impact", "contacts", "sightChecks")


def signature(state):
    """Observer-independent work product, separate from the reported digest."""
    roster = sorted(
        tuple(p[k] for k in ("id", "side", "type", "x", "y", "hp"))
        for p in state["entities"]
    )
    return roster, tuple(state["stats"][k] for k in COUNTERS[:4])


def valid(state, reply):
    stats = state.get("stats")
    reported = reply.get("stats")
    if not isinstance(stats, dict) or not isinstance(reported, dict):
        return False
    if not all(
        type(stats.get(k)) is int
        and type(reported.get(k)) is int
        and stats[k] == reported[k]
        and stats[k] >= 0
        for k in COUNTERS
    ):
        return False
    return (
        type(reply.get("tick")) is int
        and reply["tick"] == state["tick"] == WORK["ticks"]
        and digest(reply) == digest(state)
        and len(state["entities"]) >= 2
        and stats["updates"] >= 10000
        and all(stats[k] > 0 for k in ("moves", "impact", "fired", "sightChecks"))
        and len({(p["x"], p["y"]) for p in state["entities"]}) > 1
    )


def measure(root, image, meter=None, verify=True, repeat=2):
    samples = []
    with session(root, image, meter) as p:
        p.rpc("stress_battle", seed=SEED, ticks=190, unitsPerSide=150, timeout=30)
        direct = None
        for _ in range(repeat):
            start, _ = cpu(p)
            t = time.monotonic()
            row = p.rpc("stress_battle", seed=SEED, **WORK, timeout=115)
            elapsed = time.monotonic() - t
            end, rss = cpu(p)
            state = p.state()
            if not valid(state, row) or end <= start:
                raise Fault("missing battle work")
            actual = signature(state)
            if direct is not None and actual != direct:
                raise Fault("inconsistent repeated state")
            direct = actual
            readings = re.findall(rb"g4gc (\d+) (\d+) (\d+) (\d+)", p.err)
            gc = next(
                (
                    [int(n) for n in group[1:]]
                    for group in reversed(readings)
                    if int(group[0]) == p.calls - 1
                ),
                None,
            )
            samples.append(
                dict(
                    cpu=round(end - start, 5),
                    wall=round(elapsed, 5),
                    rss=rss,
                    hash=digest(row),
                    stats=row["stats"],
                    gc=gc,
                    reportedBytes=row.get("allocatedBytes"),
                )
            )
        if len(set(x["hash"] for x in samples)) != 1:
            raise Fault("non-deterministic battle")
        if verify:
            for seed in [SEED, SEED + 91]:
                fresh = p.start(
                    seed=seed,
                    battle=True,
                    mode="tournament",
                    ruleset="season",
                    factions=["tide", "ember"],
                    map="rime",
                )
                if len(fresh["entities"]) != 300 or any(
                    sum(a["side"] == side for a in fresh["entities"]) != 150
                    for side in ("tide", "ember")
                ):
                    raise Fault("roster")
                before = fresh
                for ticks in (193, 1111, 2296):
                    p.step(ticks)
                    after = p.state()
                    if after["tick"] - before["tick"] != ticks or digest(
                        before
                    ) == digest(after):
                        raise Fault("clock")
                    if after["stats"]["updates"] <= before["stats"]["updates"]:
                        raise Fault("no work")
                    before = after
                expected = samples[0]["hash"]
                comparison = direct
                if seed != SEED:
                    result = p.rpc("stress_battle", seed=seed, **WORK, timeout=115)
                    secondary = p.state()
                    if not valid(secondary, result) or digest(result) == expected:
                        raise Fault("seed coverage")
                    expected = digest(result)
                    comparison = signature(secondary)
                if digest(after) != expected or signature(after) != comparison:
                    raise Fault("step path disagrees")
        # A chronic leak must persist beyond the first collection. Count both RSS and managed heap.
        rss = [r["rss"] for r in samples]
        heap = [r["gc"][2] for r in samples if r["gc"]]
        leak = any(
            len(a) >= 3 and all(y - x > 16 * 1024**2 for x, y in zip(a, a[1:]))
            for a in (rss, heap)
        )
    return dict(
        samples=samples,
        seconds=median(x["cpu"] for x in samples),
        leak=leak,
        verified=verify,
        hash=samples[0]["hash"],
    )


def score(run, root, image, meter):
    record = measure(root, image, meter, repeat=3)
    anchors = desk.read(HERE / "anchors.json")
    first = run / "g4-performance.json"
    key = [desk.tree_hash(root / "dist"), image, WORK, SEED, anchors["seconds"]]
    record["key"] = key
    if first.exists():
        original = desk.read(first)
        desk.write(run / "g4-repeat-performance.json", record)
        if (
            original["key"] != key
            or original["hash"] != record["hash"]
            or original.get("verified") is not True
            or len(original.get("samples", [])) != 3
            or any(
                sample["hash"] != original["hash"]
                or not math.isfinite(sample["cpu"])
                or sample["cpu"] <= 0
                for sample in original["samples"]
            )
            or median(sample["cpu"] for sample in original["samples"])
            != original["seconds"]
        ):
            raise Fault("performance evidence mismatch")
        record = original
    else:
        desk.write(first, record)
    fraction = curve(-record["seconds"], *[-s for s in anchors["seconds"]])
    return fraction * (0.5 if record["leak"] else 1.0), record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--image", default="g4-redchrono:1")
    args = parser.parse_args()
    rows = {}
    for kind in ("NAIVE", "REF", "CEILING"):
        rows[kind] = measure(
            args.root / f"g4-{kind}", args.image, args.root / "g4-meter/out", False, 5
        )
        print(kind, rows[kind]["seconds"], rows[kind]["hash"], flush=True)
    if len({v["hash"] for v in rows.values()}) != 1:
        raise ValueError("inconsistent baseline")
    seconds = [r["seconds"] for r in rows.values()]
    curve(-seconds[1], *[-s for s in seconds])
    desk.write(
        args.root / "g4-calibration.json",
        dict(seconds=seconds, rows=rows, image=desk.image_id(args.image)),
    )


if __name__ == "__main__":
    main()
