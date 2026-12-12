"""Check the sealed Marmalade desks with the repository grader and the host Blender.

Use only with the trusted output from reproduce.py. Both replays run in private
copies. The host adapter translates the container mount paths for Blender.
"""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tasks.creation import desk
from tasks.creation.grading import grade
from tasks.d.d1 import blender_runtime as runtime


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reader(blender, storage):
    """Keep all measurement code intact and redirect its fixed output path."""
    path = storage / "inspect_blend.py"
    output = storage / "report.json"
    source = (runtime.SCRIPTS / path.name).read_text()
    target = 'Path("/output/report.json")'
    check(source.count(target) == 1, "The Blender I/O contract changed")
    path.write_text(source.replace(target, f"Path({str(output)!r})"))

    def inspect(image, work, operation, payload, scene=runtime.SCENE):
        output.unlink(missing_ok=True)
        args = json.dumps(payload, allow_nan=False).replace("/workspace/", str(work) + "/")
        cmd = [
            blender,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--offline-mode",
            "--threads",
            "4",
            "--python-exit-code",
            "66",
            str(work / scene),
            "--python",
            str(path),
            "--",
            operation,
            args,
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=210)
        if result.returncode or not output.exists():
            raise RuntimeError((result.stdout + result.stderr)[-1000:].decode(errors="replace"))
        return {"result": desk.read(output)}

    return inspect


def rows(run):
    with (run / "checks.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def replay(out, blender):
    full, short = out / "d04-full", out / "d04-prefix"
    long_m, short_m = (desk.load(run, "d1") for run in (full, short))
    for run, m in ((full, long_m), (short, short_m)):
        desk.verify(run, m)
        check(m["case"] == "d04" and m["status"] == "complete" and m["image"] == long_m["image"], run.name)
    check(long_m["targets"] == [1, 2, 3, 4, 5] and short_m["targets"] == [5], "Wrong run scope")
    check(
        [p["snapshot_tree_hash"] for p in short_m["prefix"]]
        == [b["snapshot_tree_hash"] for b in long_m["blocks"][:4]],
        "Prefix drift",
    )
    original = desk.read(full / "grade.json")
    partial = desk.read(short / "grade.json")
    check(original["valid"] and original["total"] == 100 and partial["scope_complete"], "Incomplete runs")
    checks = rows(full)
    check(all(row["status"] == "pass" for row in checks), "Review all weighted and zero-point checks")
    w05 = [row for row in checks if row["window"] == "W05"]
    check(w05 == rows(short), "The short branch has different W05 measurements")
    stages = {}
    for block in long_m["blocks"]:
        window = block["window"]
        stages[window] = round(sum(float(r["awarded"]) for r in checks if r["window"] == window), 4)
    version = subprocess.check_output([blender, "--version"], text=True).splitlines()[0]
    check(version.startswith("Blender 4.2.5"), version)
    scores = {}
    with TemporaryDirectory(prefix="d04-replay-", dir=out) as tmp:
        storage = Path(tmp)
        for label in ("docker", "host"):
            copy = storage / label
            shutil.copytree(full, copy)
            shutil.rmtree(copy / "review")
            for name in ("grade.json", "checks.csv", "audit.json"):
                (copy / name).unlink()
            if label == "host":
                with patch.object(runtime, "inspect", reader(blender, storage)):
                    scores[label] = grade(copy)
            else:
                scores[label] = grade(copy)
            desk.verify(copy, desk.load(copy, "d1"))
            print(label, scores[label]["total"], flush=True)
            check(scores[label] == original and rows(copy) == checks, f"{label} evidence mismatch")
    short_points = partial["observed_points"]
    check(short_points == partial["observed_possible_points"] == stages["W05"], "Incomplete isolated W05")
    replay_log = dict(
        blender=version,
        container_image=long_m["image"],
        docker_network="none",
        inspector_sha256=digest(runtime.SCRIPTS / "inspect_blend.py"),
        grader_sha256=digest(runtime.SCRIPTS.parent / "grade.py"),
        docker=scores["docker"]["total"],
        host=scores["host"]["total"],
        delta=scores["host"]["total"] - scores["docker"]["total"],
        equal_rows=len(checks),
        windows=stages,
        prefix=dict(
            source=short_m["prefix"][-1]["snapshot_tree_hash"],
            window="W05",
            long=stages["W05"],
            short=short_points,
            possible=partial["observed_possible_points"],
            delta=short_points - stages["W05"],
            identical_rows=len(w05),
            glb_identical=digest(full / "snapshots/5/exports/cat.glb")
            == digest(short / "snapshots/5/exports/cat.glb"),
        ),
    )
    with TemporaryDirectory(prefix="d04-reimport-", dir=out) as tmp:
        script = Path(shutil.copy(Path(__file__).with_name("roundtrip.py"), tmp))
        check(
            digest(full / "snapshots/4/scene/scene.blend")
            == digest(full / "snapshots/5/scene/scene.blend"),
            "W05 edited the neutral scene",
        )
        result = runtime._run(
            long_m["image"], full / "snapshots/5", script, output=Path(tmp), prefix="d04-clean"
        )
        check(not result["status"], result["output"][-700:])
        shutil.copyfile(Path(tmp) / "roundtrip.json", out / "d04-roundtrip.json")
    desk.verify(full, long_m)
    desk.write(out / "d04-replay.json", replay_log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("blender", type=Path)
    args = parser.parse_args()
    replay(args.out.resolve(), args.blender.resolve())
