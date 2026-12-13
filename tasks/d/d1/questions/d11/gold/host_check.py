"""Independently open trusted D11 gold/control snapshots in host Blender 4.2.5.

The published score is always the one produced by the ordinary Docker path.
The host copy is strictly a reproduction check on trusted artist-created files.
"""

import argparse
import csv
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tasks.creation import desk, grading
from tasks.d.d1.blender_runtime import artifact
from tasks.d.d3 import grade as lamp_grade, runtime


def reproduce(run, destination, executable):
    manifest = desk.load(run, "d3")
    desk.verify(run, manifest)
    if manifest["case"] != "d11" or manifest["status"] != "complete":
        raise ValueError("Expected a completed D11 run")
    docker = desk.read(run / "grade.json")
    if not docker["valid"]:
        raise ValueError("Expected valid sealed Docker evidence")
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("manifest.json", "trace", "snapshots", "sealed-evidence", *desk.EVIDENCE_DIRS):
        source = run / name
        if source.is_dir():
            shutil.copytree(source, destination / name)
        elif source.is_file():
            shutil.copyfile(source, destination / name)
    version = subprocess.check_output([executable, "--version"], text=True).splitlines()[0]
    if not version.startswith("Blender 4.2.5 "):
        raise ValueError(version)
    with TemporaryDirectory(prefix="d11-native-") as tmp:
        staging = Path(tmp)
        script = staging / "inspect_lamp.py"
        for file in runtime.SCRIPTS.glob("*.py"):
            shutil.copyfile(file, staging / file.name)
        original = script.read_text()
        report = staging / "report.json"

        def inspect(image, work, operation, args=None, scene=runtime.SCENE):
            candidate = artifact(work, scene)
            if not candidate or candidate.stat().st_size > 64_000_000:
                return {"error": "Missing or oversized Blender scene"}
            report.unlink(missing_ok=True)
            # Relocate two Docker paths, leaving the probe and grader logic identical.
            source = original.replace('Path("/output/report.json")', f"Path({str(report)!r})")
            source = source.replace(
                'Path("/workspace/exports/lamp.glb")', f"Path({str(work.resolve() / runtime.GLB)!r})"
            )
            script.write_text(source)
            translated = json.dumps(args or {}, allow_nan=False)
            subprocess.run(
                [
                    executable,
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
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                timeout=180,
            )
            return runtime.read_report(staging)

        with patch.object(lamp_grade, "probe", inspect):
            native = grading.grade(destination)
    if not native["valid"]:
        raise ValueError("Host reproduction failed")

    def rows(path):
        with (path / "checks.csv").open(newline="") as stream:
            return {
                (r["window"], r["check_id"]): (r["status"], float(r["awarded"])) for r in csv.DictReader(stream)
            }

    a, b = rows(run), rows(destination)
    result = {
        "case": "d11",
        "host": version,
        "image": manifest["image"],
        "docker_score": docker["observed_points"],
        "host_score": native["observed_points"],
        "delta": round(native["observed_points"] - docker["observed_points"], 8),
        "rows": len(a),
        "mismatches": [list(k) for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)],
        "checks_byte_identical": (run / "checks.csv").read_bytes() == (destination / "checks.csv").read_bytes(),
    }
    print(json.dumps(result, indent=2))
    desk.write(destination / "comparison.json", result)
    if result["mismatches"] or result["delta"] != 0:
        raise ValueError("Replay mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--blender", default="blender")
    args = parser.parse_args()
    reproduce(args.run.resolve(), args.destination.resolve(), args.blender)
