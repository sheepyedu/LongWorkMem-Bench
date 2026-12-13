"""Replay D1 in an isolated container and diagnose Blender's GLB bone-display geometry.

The primary run is graded by the unmodified runner. The second import is an
explicit diagnostic on identical bytes. It changes one importer option in
a temporary script, never a criterion, check value, weight or saved receipt.
"""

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
MODULE = "tasks.d.d1.questions.d06.gold.review"


def import_probe(path):
    old = "bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=disable_bone_shape)"
    new = "bpy.ops.import_scene.gltf(filepath=path, disable_bone_shape=True)"
    text = PROBE.read_text()
    if text.count(old) != 1:
        raise ValueError("Review this version of the D1 importer before proceeding")
    path.write_text(text.replace(old, new))
    return path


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


def measure(run, diagnostic, destination=None):
    manifest = desk.read(run / "manifest.json")
    windows = [block["window"] for block in manifest["blocks"]]
    with TemporaryDirectory(prefix="d06-check-") as tmp:
        job = Path(tmp)
        shutil.copyfile(run / "manifest.json", job / "manifest.json")
        (job / "snapshots").symlink_to(run / "snapshots", target_is_directory=True)
        original = runtime.SCRIPTS
        try:
            if diagnostic:
                scripts = job / "scripts"
                scripts.mkdir()
                import_probe(scripts / "inspect_blend.py")
                runtime.SCRIPTS = scripts
            checks = [i for i in grade.evaluate(job, desk.config_of(manifest)) if i.window in windows]
        finally:
            runtime.SCRIPTS = original
        grading.checks_csv(job, checks)
        if destination:
            shutil.copyfile(job / "checks.csv", destination)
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
        "d06-replay-" + uuid4().hex,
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
    if manifest["case"] != "d06" or manifest["sealed"] != 8:
        raise ValueError("Expected sealed D06")
    output.mkdir(parents=True, exist_ok=True)
    report = desk.read(run / "grade.json")
    with ThreadPoolExecutor(1) as pool:
        container = pool.submit(offline, run, manifest["image"])
        diagnostic = measure(run, True, output / (run.name + "-diagnostic.csv"))
        replay = container.result()
    raw = replay["official"]
    if (
        raw["checks_sha256"] != digest(run / "checks.csv")
        or raw["points"] != report["observed_points"]
        or raw["dimensions"] != report["dimensions"]
        or raw["possible"] != report["observed_possible_points"]
        or diagnostic != replay["diagnostic"]
    ):
        raise RuntimeError(f"Replay mismatch in {run.name}: {replay} {diagnostic}")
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
        diagnostic=diagnostic,
        host=report["observed_points"],
        offline=raw["points"],
        delta=raw["points"] - report["observed_points"],
        diagnostic_offline=replay["diagnostic"]["points"],
        network="none",
    )
    save(output / (run.name + ".json"), result)
    print(run.name, raw["points"], diagnostic["points"], "delta", result["delta"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("runs", nargs="*", type=Path)
    args = parser.parse_args()
    if args.inside:
        runtime.inspect = local_inspect
        run = Path("/sealed")
        print(
            json.dumps(dict(official=measure(run, False), diagnostic=measure(run, True)), allow_nan=False)
        )
    else:
        if not args.output or not args.runs:
            parser.error("supply --output and the run directories")
        for run in args.runs:
            review(run, args.output)


if __name__ == "__main__":
    main()
