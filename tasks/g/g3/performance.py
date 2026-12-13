"""Time the actual pipe, verify independent workload witnesses, preserve measured inputs on replay."""

import math
import re
import statistics
import subprocess
import threading
import time
import uuid
from pathlib import Path

from tasks.creation import desk

from .eval_driver import Fault, session

ROOT = Path(__file__).parent
JOBS = desk.read(ROOT / "workloads.json")


def curve(q, base, ref, ceil):
    if not base < ref < ceil:
        raise ValueError("anchors out of order")
    if q <= base:
        return 0.0
    if q <= ref:
        return 0.85 * (q - base) / (ref - base)
    return 0.85 + 0.15 * math.log10(1 + 9 * min(1, (q - ref) / (ceil - ref)))


def build_meter(root, image):
    directory = root / "g3-meter-v15"
    if (directory / "Meter.dll").exists():
        return directory
    directory.mkdir(exist_ok=True)
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--name",
            "g3-meter-" + uuid.uuid4().hex[:16],
            "--network=none",
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "-v",
            f"{ROOT.resolve()}/meter:/meter:ro",
            "-v",
            f"{directory}:/out",
            "-w",
            "/tmp",
            image,
            "sh",
            "-ec",
            "cp /meter/* ./; cp /opt/g3/NuGet.Config .; dotnet build -c Release -o /out",
        ],
        check=True,
        timeout=60,
        stdout=subprocess.DEVNULL,
    )
    return directory


def sample(name, rows, done):
    while not done.is_set():
        try:
            out = subprocess.check_output(
                ["docker", "top", name, "-eo", "pid,rss"], text=True, stderr=-3, timeout=3
            )
            rows.append(sum(int(n.split()[1]) for n in out.splitlines()[1:] if len(n.split()) == 2))
        except (subprocess.SubprocessError, OSError):
            pass
        done.wait(0.035)


def leak(samples):
    # Ignore cold start. Compare median RSS in equal time slices, in KiB.
    vals = samples[len(samples) // 5 :]
    if len(vals) < 5:
        return False
    bins = [
        statistics.median(vals[i * len(vals) // 5 : (i + 1) * len(vals) // 5]) for i in range(5)
    ]
    return bins[-1] - bins[0] > 65536 and all(b > a + 2048 for a, b in zip(bins, bins[1:]))


def start_diagnostic(c, independent=False):
    try:
        return c.start()
    except Fault as exc:
        if not independent or str(exc) != "rejected init":
            raise
    return c.start(ruleset="classic")


def measure(root, snapshot, image, repeats=2, *, independent=False):
    from .eval_driver import command

    command(snapshot / "dist")
    meter = build_meter(root, image)
    results = []
    rss = []
    with session(snapshot, image, meter) as c:
        initial = start_diagnostic(c, independent)
        for n in [0] + [1] * repeats + [2]:
            req, expected = JOBS[n]
            done = threading.Event()
            readings = []
            thread = threading.Thread(target=sample, args=(c.name, readings, done), daemon=True)
            if n:
                thread.start()
            c.err.clear()
            begin = c.allocations() if c.allocations else None
            try:
                t = time.monotonic()
                data = c.rpc("stress_bench", **req, timeout=65)
                elapsed = time.monotonic() - t
                end = c.allocations() if begin is not None else None
            finally:
                done.set()
                if n:
                    thread.join()
            # Force the process through its next ReadLine before collecting the managed counter.
            if c.state() != initial:
                raise Fault("stress changed active state")
            deltas = re.findall(f"managedDelta={c.calls - 1}:([0-9]+)".encode(), c.err)
            streams = end is not None and end >= begin
            if not expected.items() <= data.items() or any(
                isinstance(data[k], bool) for k in expected
            ):
                raise Fault("stress workload mismatch")
            if (
                type(data.get("allocatedBytes")) not in (int, float)
                or data["allocatedBytes"] < 0
                or int(data["allocatedBytes"]) != data["allocatedBytes"]
            ):
                raise Fault("invalid allocation sample")
            rss.extend(readings)
            results.append(
                dict(
                    job=n,
                    seconds=elapsed,
                    reported=data["allocatedBytes"],
                    hash=data["hash"],
                    measured=(end - begin) if streams else (int(deltas[0]) if deltas else None),
                    counter="process" if streams else ("reader" if deltas else None),
                    rssKiB=readings,
                )
            )
    if not rss:
        raise Fault("no RSS sample")
    if len(set(row["hash"] for row in results if row["job"] == 1)) != 1:
        raise Fault("non-deterministic run")
    full = results[1:]
    measured = [row["measured"] for row in full if row["measured"] is not None]
    return dict(
        samples=results,
        initialRuleset=initial.get("ruleset"),
        seconds=statistics.median(row["seconds"] for row in full),
        peakKiB=max(rss),
        managedPerFrame=statistics.median(measured) / 3600 if measured else None,
        reportedPerFrame=statistics.median(row["reported"] for row in full) / 3600,
        leak=leak(rss) or any(leak(row["rssKiB"]) for row in full),
    )


def credit(measurement):
    a = desk.read(ROOT / "anchors.json")
    raw = curve(-measurement["seconds"], -a["base"], -a["ref"], -a["ceil"])
    return raw * (0.5 if measurement["leak"] else 1)


def grade(run, snapshot, image, *, independent=False):
    # Wall clocks are observations. Always repeat the workload, but do not re-roll the original measurement.
    record = run / "performance.json"
    fresh = measure(run, snapshot, image, independent=independent)
    key = dict(
        dist=desk.tree_hash(snapshot / "dist"),
        image=image,
        oracle=desk.file_digest(ROOT / "workloads.json"),
    )
    if record.exists():
        original = desk.read(record)
        if original["identity"] != key:
            raise Fault("measurement owner changed")
        desk.write(run / "replay-performance.json", dict(fresh=fresh, freshCredit=credit(fresh)))
        evidence = original["observation"]
    else:
        evidence = fresh
        desk.write(record, dict(identity=key, observation=evidence))
    return credit(evidence), {k: v for k, v in evidence.items() if k != "samples"}


def calibrate(folder, image):
    from .controls import build

    folder.mkdir(parents=True)
    values = {}
    for name, flag in (("ref", "REF"), ("ceil", "CEILING"), ("base", "NAIVE")):
        path = folder / name
        build(path, image, flag)
        data = measure(folder, path / "work", image, 4)
        desk.write(folder / (name + ".json"), data)
        print(name, {k: v for k, v in data.items() if k != "samples"}, flush=True)
        values[name] = data["seconds"]
    assert values["base"] > values["ref"] > values["ceil"] > 0
    desk.write(folder / "anchors.json", values)


if __name__ == "__main__":
    import sys

    calibrate(Path(sys.argv[1]).resolve(), desk.image_id("g3-thunderwing:1"))
