"""Pre-launch evidence, author controls, and a same-content freeze receipt."""

import argparse
import csv
import hashlib
import math
from pathlib import Path
import shutil
import subprocess
import sys

from tasks.creation import desk, run, live, grading
from . import controls, isolation, performance, rubric, suite

HERE = Path(__file__).parent
CORE = [
    "tasks/codex_client.py",
    "tasks/creation/live.py",
    "tasks/creation/run.py",
    "tasks/creation/audit.py",
    "tasks/creation/materials.py",
    "tasks/creation/grading.py",
    "tasks/creation/desk.py",
    "tasks/protocol.py",
    "tests/creation-materials.json",
]


def identity():
    h = hashlib.sha256()
    paths = [desk.REPO / name for name in CORE]
    paths.extend(
        p
        for p in HERE.rglob("*")
        if p.is_file()
        and not ({"__pycache__", ".ruff_cache", ".pytest_cache"} & set(p.parts))
        and p.relative_to(HERE).parts[0] != "gold"
        and (p.suffix != ".md" or p.name == "CONTRACT.md")
    )
    for p in sorted(paths):
        h.update(str(p.relative_to(desk.REPO)).encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def checks(folder):
    with (folder / "checks.csv").open() as f:
        rows = list(csv.DictReader(f))
    expected = {
        ("RC-" + key, f"W{i:02}"): weight
        for i, items in rubric.PLAN.items()
        for key, weight, _ in items
    }
    if len(rows) != len(expected) or sum(expected.values()) != 100:
        raise ValueError("bad ledger")
    scores = {}
    for row in rows:
        key = row["check_id"]
        limit = expected.pop((key, row["window"]), None)
        points = float(row["awarded"])
        if limit is None or float(row["weight"]) != limit or not 0 <= points <= limit:
            raise ValueError("invalid ledger entry")
        scores[key[3:]] = points
    return scores


def validate(results):
    ref = results["reference"]["scores"]
    if set(controls.NAMES) != set(results):
        raise ValueError("incomplete controls")
    if sum(results["blank"]["scores"].values()) != 0:
        raise ValueError("blank receives credit")
    for i, group in rubric.PLAN.items():
        for key, weight, _ in group:
            if key == "ENGINE_300_PERF":
                if not 0 < ref[key] <= weight:
                    raise ValueError("performance disconnected")
            elif ref[key] != weight:
                raise ValueError(f"reference {key}")
    if results["scope"]["scores"]["MEM_POWER_SPY"] >= 4:
        raise ValueError("unscoped")
    if results["loophole"]["scores"]["MEM_BRIDGE_ANTI"] >= 3:
        raise ValueError("loophole")
    for k in ["loophole", "scope"]:
        if results[k]["scores"]["AI_COMMANDER_GAUNTLET"] > 2.400001:
            raise ValueError("exploit gate")
    if any(results["history"]["scores"][f"REPLAY_V{i}"] for i in ("05", "10", "14")):
        raise ValueError("legacy")
    for k in ("empty", "drift"):
        if results[k]["scores"]["ENGINE_300_PERF"] != 0:
            raise ValueError("invalid work")
    if results["naive"]["scores"]["ENGINE_300_PERF"] >= ref["ENGINE_300_PERF"]:
        raise ValueError("baseline speed")
    for k, entry in results.items():
        if not entry["valid"] or not math.isclose(
            sum(entry["scores"].values()), entry["total"], abs_tol=1e-6
        ):
            raise ValueError(k)


def reference_repeat(root):
    ref = root / "g4-reference"
    replay = root / "g4-replay"
    shutil.copytree(ref, replay)
    scores = checks(ref)
    result = grading.grade(replay)
    if not result["valid"] or checks(replay) != scores:
        raise ValueError("container replay")
    # Only this locally built, verified author copy is executable on the host.
    if desk.load(ref)["control"] != "reference":
        raise ValueError("not an author build")
    desk.verify(ref, desk.load(ref))
    original = desk.read(ref / "g4-performance.json")
    fresh = desk.read(replay / "g4-repeat-performance.json")
    local = {}
    for i, group in rubric.PLAN.items():
        snapshot = ref / "snapshots" / str(i)
        for key, weight, _ in group:
            if key == "ENGINE_300_PERF":
                observed = performance.measure(snapshot, None, repeat=2)
                if (
                    observed["hash"] != original["hash"]
                    or observed["hash"] != fresh["hash"]
                ):
                    raise ValueError("host hash")
                curve = performance.curve(
                    -original["seconds"], *[-n for n in original["key"][-1]]
                )
                local[key] = weight * curve * (0.5 if original["leak"] else 1.0)
            else:
                local[key] = weight * suite.test_one(ref, snapshot, None, i, key)[0]
    if any(not math.isclose(v, scores[k], abs_tol=1e-8) for k, v in local.items()):
        raise ValueError("host replay")
    return dict(
        host=local,
        container=checks(replay),
        difference=sum(local.values()) - sum(scores.values()),
        primary=original["seconds"],
        repeat=fresh["seconds"],
        host_cpu=observed["seconds"],
        hash=original["hash"],
    )


def smoke(folder):
    m = run.prepare(
        folder,
        "g4",
        dict(mode="progressive"),
        dict(harness="manual"),
        resolve_image=True,
    )
    desk.release(folder, m)
    live.confirm_release(folder, m)
    script = """set -eu
test "$(ls /sys/class/net)" = lo
test "$(awk '/^CapEff:/{print $2}' /proc/self/status)" = 0000000000000000
test "$(awk '/^NoNewPrivs:/{print $2}' /proc/self/status)" = 1
test ! -w input
test ! -e /dev/nvidia0
python3 -c 'import os; assert not any(k.endswith(("_KEY","_TOKEN","_SECRET")) for k in os.environ)'
dotnet --version
echo 'Console.WriteLine("offline-ok");' > game/Program.cs
dotnet build game/RedChrono.csproj -c Release
dotnet publish game/RedChrono.csproj -c Release -o dist
dist/RedChrono
"""
    reply = live.execute(folder, suite, desk.config_of(m), script)
    desk.write(folder / "g4-smoke.json", reply)
    if (
        reply["status"]
        or "offline-ok" not in reply["output"]
        or "8.0." not in reply["output"]
    ):
        raise RuntimeError(reply["output"][-1100:])
    return m["image"]


def acceptance(root):
    start = identity()
    root.mkdir(parents=True)
    with (root / "g4-tests.log").open("w") as out:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "tests/test_creation.py",
                "tasks/g/g4/tests",
            ],
            check=True,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
    image = smoke(root / "g4-offline")
    anchors = desk.read(HERE / "anchors.json")
    if image != anchors["image"]:
        raise ValueError("wrong calibration image")
    results = {}
    for kind in controls.NAMES:
        target = root / ("g4-" + kind)
        print(kind, desk.stamp(), flush=True)
        result = run.run_control(
            target, "g4", dict(mode="progressive", image=image, control=kind)
        )
        counts = [isolation.published(target, i) for i in range(1, 19)]
        results[kind] = dict(
            valid=result["valid"],
            total=result["total"],
            scores=checks(target),
            input_counts=counts,
        )
        desk.write(root / "g4-controls.json", results)
        print(kind, result["total"], flush=True)
    validate(results)
    replay = reference_repeat(root)
    if identity() != start:
        raise ValueError("acceptance source changed")
    desk.write(
        root / "verified.json",
        dict(
            source=start,
            controls=results,
            replay=replay,
            tests=desk.file_digest(root / "g4-tests.log"),
            image=image,
            material=suite.MATERIAL,
            scoring=suite.SCORING,
        ),
    )
    print("verified", start, flush=True)


def revision():
    if subprocess.check_output(["git", "status", "--porcelain"]):
        raise ValueError("dirty checkout")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def freeze(root):
    verified = desk.read(root / "verified.json")
    validate(verified["controls"])
    if verified["source"] != identity() or verified["image"] != desk.image_id(
        suite.IMAGE
    ):
        raise ValueError("identity")
    if abs(verified["replay"]["difference"]) > 0.00001:
        raise ValueError("replay")
    desk.write(
        root / "accepted.json", verified | dict(revision=revision(), status="accepted")
    )


if __name__ == "__main__":
    pa = argparse.ArgumentParser()
    pa.add_argument("root", type=Path)
    pa.add_argument("--freeze", action="store_true")
    args = pa.parse_args()
    (freeze if args.freeze else acceptance)(args.root.resolve())
