"""Compare host receipts with a complete second pass in a single offline grader.

Only frozen submissions and receipts enter this grader. There is no Docker
socket, no model client and no participant interaction.
"""

import argparse
import json
from pathlib import Path
from shutil import copyfile
import subprocess
from uuid import uuid4

from tasks.creation import desk
from tasks.creation.grading import checks_csv, summarize
from . import grade, witness
from .runtime import NO_SCENE, PROGRAMS, SCENE, SCRIPTS, artifact, measurement


def local_probe(_image, work, payload, *, scene=SCENE):
    target = Path("/output/report.json")
    target.unlink(missing_ok=True)
    args = [
        "blender",
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "--offline-mode",
        "--threads",
        "4",
        "--python-exit-code",
        "66",
    ]
    if scene is not NO_SCENE:
        path = artifact(work, scene)
        if not path or path.stat().st_size > 128_000_000:
            return {"error": "Missing or oversized scene"}
        args.append(str(path))
    args += ["--python", "/scripts/inspect_blend.py", "--", json.dumps(payload)]
    try:
        result = subprocess.run(
            args, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180
        )
    except subprocess.TimeoutExpired:
        return measurement(None, 1)
    return measurement(artifact(target.parent, target.name), result.returncode)


def local_render(_image, work, payload):
    name = Path(witness.view_path(payload["subject"], payload["views"][0])).name
    target = Path("/output") / name
    target.unlink(missing_ok=True)
    args = [
        "blender",
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "--offline-mode",
        "--threads",
        "4",
        "--python-exit-code",
        "66",
        str(work / SCENE),
        "--python",
        "/scripts/render.py",
        "--",
        json.dumps(payload),
    ]
    try:
        result = subprocess.run(
            args, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180
        )
    except subprocess.TimeoutExpired:
        return None
    return None if result.returncode else witness.pixels(artifact(target.parent, name))


def inside():
    copyfile(PROGRAMS / "render.py", "/scripts/render.py")
    copyfile(SCRIPTS / "inspect_blend.py", "/scripts/measure.py")
    copyfile(PROGRAMS / "inspect_blend.py", "/scripts/inspect_blend.py")
    grade.probe = local_probe
    evidence = grade.collect(Path("/sealed"), {"image": None}, renderer=local_render)
    checks = list(grade.rubric(evidence))
    checks_csv(Path("/output"), checks)
    points = summarize([f"W{i:02d}" for i in range(1, 11)], checks)[0]
    print(
        json.dumps(
            dict(
                dimensions=points,
                total=sum(points.values()),
                checks=desk.file_digest(Path("/output/checks.csv")),
                evidence=desk.digest(json.dumps(json.loads(json.dumps(evidence)), sort_keys=True).encode()),
            )
        )
    )


def compare(run, review_dir=None):
    from .review import source_manifest

    manifest = source_manifest(run)
    if manifest["scoring_version"] == "redhood-score/1" and review_dir is None:
        raise ValueError("Review the frozen submission first and pass --review-dir")
    desk.verify(run, manifest)
    if manifest["sealed"] != 10:
        raise ValueError("Expected ten sealed windows")
    mounts = [
        (desk.REPO / "tasks", "/code/tasks"),
        (run / "snapshots", "/sealed/snapshots"),
        (run / "snapshots/10", "/workspace"),
        (run / "sealed-evidence", "/sealed/sealed-evidence"),
    ]
    args = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        "d17-replay-" + uuid4().hex,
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
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONPATH=/code:/opt/d17",
    ]
    for folder in ("/tmp", "/scripts", "/output"):
        args += ["--tmpfs", folder + ":rw,nosuid,nodev,size=384m"]
    for src, dest in mounts:
        args += ["-v", f"{src}:{dest}:ro"]
    args += [
        manifest["image"],
        "/opt/blender/4.2/python/bin/python3.11",
        "-m",
        "tasks.d.d9.offline_replay",
        "--inside",
    ]
    remote = json.loads(subprocess.check_output(args, text=True, timeout=2300))
    report = desk.read(run / "grade.json")
    if review_dir is not None:
        review = desk.read(review_dir / "adjudication.json")
        if review["source"] != desk.file_digest(run / "manifest.json"):
            raise ValueError("Review belongs to another submission")
        e = desk.read(review_dir / "evidence.json")
        e["retention"] = {int(k): v for k, v in e["retention"].items()}
        report = dict(
            total=review["score"], dimensions=summarize(manifest["windows"], list(grade.rubric(e)))[0]
        )
    local = dict(
        total=report["total"],
        dimensions=report["dimensions"],
        checks=desk.file_digest((review_dir or run) / "checks.csv"),
        evidence=desk.digest(
            json.dumps(
                desk.read(review_dir / "evidence.json" if review_dir else run / "review/d17/evidence.json"),
                sort_keys=True,
            ).encode()
        ),
    )
    result = dict(host=local, container=remote, delta=remote["total"] - local["total"])
    if local != remote:
        raise AssertionError(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--review-dir", type=Path)
    args = parser.parse_args()
    if args.inside:
        inside()
    else:
        print(json.dumps(compare(args.run.resolve(), args.review_dir), indent=2))
