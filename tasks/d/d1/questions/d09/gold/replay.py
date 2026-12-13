"""Re-evaluate all eight D09 snapshots inside one separate, networkless container."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

from tasks.creation import desk
from tasks.creation.grading import checks_csv, summarize
from tasks.d.d1 import blender_runtime as runtime, grade

HERE = Path(__file__).resolve().parent
PROBE = runtime.SCRIPTS / "inspect_blend.py"


def local_probe(image, work, op, payload, scene=runtime.SCENE):
    # One enclosing offline container runs all of the child Blender processes.
    # Only the absolute file paths change in this transport.
    file = Path("/output/report.json")
    file.unlink(missing_ok=True)
    cmd = [
        "blender",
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
        str(PROBE),
        "--",
        op,
        json.dumps(payload).replace("/workspace/", str(work) + "/"),
    ]
    test = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=180)
    if test.returncode:
        raise RuntimeError(test.stdout[-800:] + test.stderr[-800:])
    return {"result": desk.read(file)}


def evidence(folder):
    return desk.digest(
        json.dumps(
            {p.name: desk.read(p) for p in sorted((folder / "review/blender").glob("*.json"))},
            sort_keys=True,
        ).encode()
    )


def record(root, dimensions, total):
    return dict(
        dimensions=dimensions,
        total=total,
        checks=desk.file_digest(root / "checks.csv"),
        evidence=evidence(root),
    )


def inside():
    run = Path("/sealed")
    m = desk.load(run, "d1")
    assert m["case"] == "d09" and m["sealed"] == 8 and len(m["blocks"]) == 8
    root = Path("/tmp/d09")
    root.mkdir()
    shutil.copyfile(run / "manifest.json", root / "manifest.json")
    (root / "snapshots").symlink_to(run / "snapshots", target_is_directory=True)
    runtime.inspect = local_probe
    checks = grade.evaluate(root, desk.config_of(m))
    checks_csv(root, checks)
    dimensions = summarize(m["windows"], checks)[0]
    return record(root, dimensions, round(sum(dimensions.values()), 8))


def compare(run, store):
    m = desk.load(run, "d1")
    desk.verify(run, m)
    original = desk.read(run / "grade.json")
    assert original["valid"]
    host = record(run, original["dimensions"], original["total"])
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        "d09-replay-" + uuid4().hex,
        "--platform",
        "linux/amd64",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "384",
        "--memory",
        "5g",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
        "-e",
        "PYTHONPATH=/code",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=384m",
        "--tmpfs",
        "/output:rw,nosuid,nodev,size=256m",
        "-v",
        f"{desk.REPO}/tasks:/code/tasks:ro",
        "-v",
        f"{run}/manifest.json:/sealed/manifest.json:ro",
        "-v",
        f"{run}/snapshots:/sealed/snapshots:ro",
        m["image"],
        "/opt/blender/4.2/python/bin/python3.11",
        "/code/" + str(HERE.relative_to(desk.REPO)) + "/replay.py",
        "--inside",
    ]
    remote = json.loads(subprocess.check_output(cmd, text=True, timeout=1800))
    result = dict(
        manifest=desk.file_digest(run / "manifest.json"),
        host=host,
        offline=remote,
        delta=remote["total"] - host["total"],
    )
    if store:
        store.mkdir(parents=True, exist_ok=True)
        desk.write(store / "replay.json", result)
    if host != remote:
        raise AssertionError(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--store", type=Path)
    args = parser.parse_args()
    if args.inside:
        assert not Path("/var/run/docker.sock").exists()
        print(json.dumps(inside()))
    else:
        print(json.dumps(compare(args.run.resolve(), args.store), indent=2))
