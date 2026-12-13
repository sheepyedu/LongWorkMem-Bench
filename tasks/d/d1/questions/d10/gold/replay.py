"""Replay D2 grading twice. In Docker the same grading module launches Blender locally.

Both runs use the real inspector and check weights. The second grader is given
only code, the manifest and the input snapshots. No host grade or evidence is
mounted in its namespace.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from tasks.creation import desk
from tasks.creation.grading import checks_csv, summarize
from tasks.d.d1 import blender_runtime as br
from tasks.d.d2 import grade


def canonical(folder):
    data = {file.name: desk.read(file) for file in sorted((folder / "review/blender").glob("*.json"))}
    if len(data) != 19 or any("result" not in v for v in data.values()):
        raise ValueError("Missing Blender evidence")
    return desk.digest(json.dumps(data, sort_keys=True, allow_nan=False).encode())


def local_inspect(image, work, operation, payload, scene=br.SCENE):
    report = Path("/output/report.json")
    report.unlink(missing_ok=True)
    if not br.artifact(work, scene):
        raise FileNotFoundError(scene)
    # Resolve absolute paths against the current seal including the W10 exports.
    params = json.dumps(payload, allow_nan=False).replace("/workspace/", str(work) + "/")
    command = [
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
        str(br.SCRIPTS / "inspect_blend.py"),
        "--",
        operation,
        params,
    ]
    res = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300, text=True)
    if res.returncode or not report.is_file():
        raise ValueError(res.stdout[-1000:])
    return {"result": desk.read(report)}


def inside():
    sealed = Path("/sealed")
    m = desk.read(sealed / "manifest.json")
    if m["case"] != "d10" or m["mode"] != "progressive" or m["sealed"] != 10:
        raise ValueError("Expected the ten D10 windows")
    # Replace only the nested Docker launcher. The inspector and rubric are unmodified.
    br.inspect = local_inspect
    checks = grade.evaluate(sealed, desk.config_of(m))
    checks_csv(Path("/output"), checks)
    points = summarize(m["windows"], checks)[0]
    interfaces = sorted(p.name for p in Path("/sys/class/net").iterdir())
    if interfaces != ["lo"]:
        raise RuntimeError("The grade container has an external network interface")
    print(
        json.dumps(
            dict(
                dimensions=points,
                total=round(sum(points.values()), 8),
                checks=desk.file_digest(Path("/output/checks.csv")),
                evidence=canonical(sealed),
                interfaces=interfaces,
            )
        )
    )


def replay(run):
    manifest = desk.load(run, "d2")
    desk.verify(run, manifest)
    if manifest["case"] != "d10" or manifest["mode"] != "progressive" or manifest["sealed"] != 10:
        raise ValueError("Expected the ten D10 windows")
    expected = desk.read(run / "grade.json")
    checks = desk.file_digest(run / "checks.csv")
    evidence = canonical(run)
    subprocess.run(
        [sys.executable, "-m", "tasks.d.d2.run", "replay", str(run)],
        cwd=desk.REPO,
        check=True,
        stdout=subprocess.DEVNULL,
        timeout=2200,
    )
    if (
        expected != desk.read(run / "grade.json")
        or checks != desk.file_digest(run / "checks.csv")
        or evidence != canonical(run)
    ):
        raise ValueError("Host replay diverged from the sealed score")
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        "d10-replay-" + uuid4().hex,
        "--platform",
        br.IMAGE_PLATFORM,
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
        "PYTHONPATH=/code",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
    ]
    for folder in ("/tmp", "/output", "/sealed/review"):
        cmd.extend(["--tmpfs", folder + ":rw,nosuid,nodev,size=384m"])
    for src, dest in [
        (desk.REPO / "tasks", "/code/tasks"),
        (Path(__file__).resolve(), "/code/replay.py"),
        (run / "snapshots", "/sealed/snapshots"),
        (run / "receipts", "/sealed/receipts"),
        (run / "manifest.json", "/sealed/manifest.json"),
    ]:
        cmd.extend(["-v", f"{src}:{dest}:ro"])
    cmd.extend([manifest["image"], "/opt/blender/4.2/python/bin/python3.11", "/code/replay.py", "--inside"])
    remote = json.loads(subprocess.check_output(cmd, text=True, timeout=2400))
    host = dict(
        total=expected["total"], dimensions=expected["dimensions"], checks=checks, evidence=evidence
    )
    if any(remote[key] != value for key, value in host.items()):
        raise ValueError(f"Container replay mismatch: {host} {remote}")
    return dict(
        host=host,
        container=remote,
        network="none",
        image=manifest["image"],
        difference=round(remote["total"] - host["total"], 8),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("--inside", action="store_true")
    a = parser.parse_args()
    if a.inside:
        inside()
    else:
        print(json.dumps(replay(a.run.resolve()), indent=2))
