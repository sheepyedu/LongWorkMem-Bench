"""Independently open trusted D03 gold/control snapshots in host Blender 4.2.5.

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
from tasks.d.d1 import blender_runtime


def reproduce(run, destination, executable):
    manifest = desk.load(run, "d1")
    desk.verify(run, manifest)
    if manifest["case"] != "d03" or manifest["status"] != "complete":
        raise ValueError("Expected a completed D03 run")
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
    with TemporaryDirectory(prefix="d03-native-") as tmp:
        staging = Path(tmp)
        script = staging / "inspect_blend.py"
        original = (blender_runtime.SCRIPTS / script.name).read_text()
        # The probe has one fixed output path inside Docker. Relocate its I/O
        # and translate /workspace in the input arguments. No metric changes.
        report = staging / "report.json"
        script.write_text(original.replace('Path("/output/report.json")', f"Path({str(report)!r})"))

        def inspect(image, work, operation, payload, scene):
            report.unlink(missing_ok=True)
            translated = json.dumps(payload, ensure_ascii=False).replace(
                "/workspace/", str(work.resolve()) + "/"
            )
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
            return {"result": json.loads(report.read_text())}

        with patch.object(blender_runtime, "inspect", inspect):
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
        "case": "d03",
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
