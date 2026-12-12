"""Run the unchanged D1 rubric on CPU and in a second, network-disabled container."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from tasks.creation import desk, grading
from tasks.d.d1 import blender_runtime as runtime, grade
from .build import digest, save

PROBE = runtime.SCRIPTS / "inspect_blend.py"
MODULE = "tasks.d.d1.questions.d09.gold.review"


def local_inspect(_image, work, operation, payload, scene=runtime.SCENE):
    """Equivalent to runtime.inspect inside an already isolated, network-free container."""
    script = runtime.SCRIPTS / "inspect_blend.py"
    output = Path("/output/report.json")
    output.unlink(missing_ok=True)
    translated = json.dumps(payload, allow_nan=False).replace("/workspace/", str(work.resolve()) + "/")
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
        str(script),
        "--",
        operation,
        translated,
    ]
    result = subprocess.run(
        cmd, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180
    )
    if result.returncode or not output.is_file():
        raise RuntimeError(result.stdout[-800:])
    return {"result": desk.read(output)}


def measure(run):
    manifest = desk.read(run / "manifest.json")
    windows = [block["window"] for block in manifest["blocks"]]
    with TemporaryDirectory(prefix="d09-check-") as tmp:
        job = Path(tmp)
        shutil.copyfile(run / "manifest.json", job / "manifest.json")
        (job / "snapshots").symlink_to(run / "snapshots", target_is_directory=True)
        checks = [i for i in grade.evaluate(job, desk.config_of(manifest)) if i.window in windows]
        grading.checks_csv(job, checks)
        dims, counts, _ = grading.summarize(windows, checks)
        path = job / "review/blender/08-roundtrip-cat__root.json"
        glb = desk.read(path)["result"] if path.exists() else None
        return dict(
            points=round(sum(dims.values()), 6),
            possible=round(sum(i.weight for i in checks), 6),
            dimensions=dims,
            counts=counts,
            checks_sha256=digest(job / "checks.csv"),
            glb=glb,
        )


def offline(run, image):
    flags = [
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
        "PYTHONPATH=/code",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
    ]
    for folder in ("/tmp", "/output"):
        flags.extend(["--tmpfs", folder + ":rw,nosuid,nodev,size=384m"])
    for src, target in (
        (desk.REPO / "tasks", "/code/tasks"),
        (run / "snapshots", "/sealed/snapshots"),
        (run / "manifest.json", "/sealed/manifest.json"),
    ):
        flags.extend(["-v", f"{src}:{target}:ro"])
    cmd = flags + [image, "/opt/blender/4.2/python/bin/python3.11", "-m", MODULE, "--inside"]
    log = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    if log.returncode:
        raise RuntimeError(log.stdout[-1600:])
    return json.loads(log.stdout.strip().splitlines()[-1])


def review(run, output):
    run = run.resolve()
    manifest = desk.load(run, "d1")
    desk.verify(run, manifest)
    if manifest["case"] != "d09" or manifest["sealed"] != 8:
        raise ValueError("Expected sealed D09")
    output.mkdir(parents=True, exist_ok=True)
    report = desk.read(run / "grade.json")
    with ThreadPoolExecutor(1) as pool:
        container = pool.submit(offline, run, manifest["image"])
        host = measure(run)
        replay = container.result()
    raw = replay
    if (
        raw["checks_sha256"] != digest(run / "checks.csv")
        or raw["points"] != report["observed_points"]
        or raw["dimensions"] != report["dimensions"]
        or raw["possible"] != report["observed_possible_points"]
        or host != replay
    ):
        raise RuntimeError(f"Replay mismatch in {run.name}: {replay} {host}")
    shutil.copyfile(run / "checks.csv", output / (run.name + "-official.csv"))
    result = dict(
        name=run.name,
        windows=manifest["targets"],
        image=manifest["image"],
        scoring=manifest["scoring_version"],
        scorer_sha256=digest(Path(grade.__file__)),
        inspector_sha256=digest(PROBE),
        manifest_sha256=digest(run / "manifest.json"),
        official=raw,
        host_replay=host["points"],
        host=report["observed_points"],
        offline=raw["points"],
        delta=raw["points"] - report["observed_points"],
        network="none",
    )
    save(output / (run.name + ".json"), result)
    print(run.name, raw["points"], "delta", result["delta"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("runs", nargs="*", type=Path)
    args = parser.parse_args()
    if args.inside:
        runtime.inspect = local_inspect
        run = Path("/sealed")
        print(json.dumps(measure(run), allow_nan=False))
    else:
        if not args.output or not args.runs:
            parser.error("supply --output and the run directories")
        for run in args.runs:
            review(run, args.output)


if __name__ == "__main__":
    main()
