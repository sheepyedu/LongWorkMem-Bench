"""Second, all-in-one offline replay for the reviewed gold sources only.

The official mark is produced by verify.py, with two isolated containers.
Here Python itself also runs in an offline container. Xvfb and the published
game share that container with Python. Never use this for untrusted entries.
"""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from tasks.creation import desk
from tasks.creation.grading import grade
from tasks.g.g2 import inspect_native
from tasks.g.g2.native.pipe import Pipe
from tasks.g.g2.native.session import Session

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


class InImageDesktop(Session):
    """Use child processes in place of nested docker run and docker top."""

    def __enter__(self):
        try:
            self.profile = Path(self.scope.enter_context(tempfile.TemporaryDirectory(prefix="g2-profile-")))
            self.screen = Pipe([sys.executable, "/opt/ruleshift/display.py"])
            self.scope.callback(self.screen.close)
            self.display = self.screen.call("ready", timeout=15)
            self.scope.callback(self._close_game)
            self._launch()
            return self
        except BaseException:
            self.scope.close()
            raise

    def _launch(self):
        self.game = Pipe([
            "env", f"DISPLAY={self.display}", f"XDG_DATA_HOME={self.profile}",
            "/usr/local/bin/ruleshift-play", str(self.project), "--width", str(self.width),
            "--height", str(self.height), "--automation",
        ])
        self.game.call("getState", timeout=55)

    def _close_game(self):
        if self.game:
            self.game.close()
            self.game = None

    def memory(self):
        # ruleshift-play execs dotnet in the same PID.
        status = Path(f"/proc/{self.game.process.pid}/status").read_text()
        return int(next(row for row in status.splitlines() if row.startswith("VmRSS:")).split()[1]) * 1024


def in_image():
    assert {line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]} == {"lo"}
    assert not Path("/var/run/docker.sock").exists()
    print("Offline replay, loopback only", flush=True)
    inspect_native.Session = InImageDesktop
    target = Path("/output")
    report = grade(target)
    print(report["valid"], report["total"], report["dimensions"], flush=True)


def comparison(folder):
    with (folder / "checks.csv").open(encoding="utf-8") as stream:
        return [(row["window"], row["check_id"], row["weight"], row["status"], row["awarded"])
                for row in csv.DictReader(stream)]


def content(folder):
    return {p.relative_to(folder): desk.file_digest(p) for p in folder.rglob("*")
            if p.is_file() and not {"bin", "obj"}.intersection(p.relative_to(folder).parts)}


def offline(source, destination):
    manifest = desk.load(source, "g2")
    desk.verify(source, manifest)
    canonical = content(HERE / "game")
    for entry in manifest["blocks"]:
        project = source / "snapshots" / str(entry["index"]) / "game"
        if content(project) != canonical or any(p.is_symlink() for p in project.rglob("*")):
            raise ValueError("This tool only replays snapshots of the checked-out gold game")
    destination.mkdir(parents=True)
    for name in ("manifest.json", "snapshots", "sealed-evidence", "trace", *desk.EVIDENCE_DIRS):
        path = source / name
        if path.is_dir():
            shutil.copytree(path, destination / name)
        elif path.is_file():
            shutil.copy2(path, destination / name)
    with tempfile.TemporaryDirectory(prefix="g2-replay-") as folder:
        staging = Path(folder)
        for pattern in ("*.py", "c1/runstate.py", "creation/*.py", "s4/*.py", "g/__init__.py",
                        "g/g2/*.py", "g/g2/native/*.py", "g/g2/gold/offline.py"):
            for file in (ROOT / "tasks").glob(pattern):
                target = staging / file.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, target)
        subprocess.run([
            "docker", "run", "--rm", "--pull=never", "--name", f"g2-offline-{os.getpid()}",
            "--user", f"{os.getuid()}:{os.getgid()}", "--network", "none", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--tmpfs", "/tmp:rw,exec,nosuid,size=768m", "--memory", "2g", "--pids-limit", "196",
            "--env", "HOME=/tmp", "--env", "PYTHONPATH=/src", "--volume", f"{staging}:/src:ro",
            "--volume", f"{destination}:/output:rw", "--entrypoint", "/usr/bin/python3",
            manifest["image"], "/src/tasks/g/g2/gold/offline.py", "--inside",
        ], check=True)
    first, second = [desk.read(p / "grade.json") for p in (source, destination)]
    if not first["valid"] or not second["valid"]:
        raise RuntimeError("Invalid evidence")
    delta = second["total"] - first["total"]
    parity = dict(difference=delta, rowsIdentical=comparison(source) == comparison(destination),
                  rows=len(comparison(source)), host=first["total"], offline=second["total"])
    print(json.dumps(parity))
    (destination / "parity.json").write_text(json.dumps(parity, indent=2) + "\n")
    if delta or not parity["rowsIdentical"]:
        raise RuntimeError("Review the per-window receipts")


if __name__ == "__main__":
    if sys.argv[1:] == ["--inside"]:
        in_image()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("source", type=Path)
        parser.add_argument("destination", type=Path)
        args = parser.parse_args()
        offline(args.source.resolve(), args.destination.resolve())
