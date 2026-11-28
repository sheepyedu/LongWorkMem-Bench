"""Regrade a published C2 trajectory from its archived workstation snapshots."""

import argparse
import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from .grade import grade


def replay(archive, image=None):
    expected = {}
    for line in (archive / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ", 1)
        if name in expected or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("Invalid checksum manifest")
        if hashlib.sha256((archive / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"Archive checksum differs: {name}")
        expected[name] = checksum
    if (
        "manifest.json" in expected
        and json.loads((archive / "manifest.json").read_bytes()).get("status")
        != "complete"
    ):
        raise ValueError("Incomplete C2 session: no ten-shift score")
    if not {"manifest.json", "artifacts.tar.gz", "grade.json"} <= expected.keys():
        raise ValueError("Missing signed archive component")
    with TemporaryDirectory(dir=os.environ.get("C2_TEST_ROOT")) as td:
        run = Path(td)
        shutil.copyfile(archive / "manifest.json", run / "manifest.json")
        with tarfile.open(archive / "artifacts.tar.gz") as src:
            src.extractall(run, filter="data")
        return grade(run, image=image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--image")
    args = parser.parse_args()
    print(json.dumps(replay(args.archive, args.image), ensure_ascii=False, indent=2))
