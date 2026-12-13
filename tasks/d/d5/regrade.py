"""Evaluate immutable D13 v1 evidence in a separate v2 review directory."""

import argparse
from pathlib import Path
import shutil

from tasks.creation import desk, grading
from . import suite


def review(source, destination):
    src, dst = source.resolve(), destination.resolve()
    if dst.exists() or dst.is_relative_to(src):
        raise ValueError("Select a fresh directory outside the submission")
    m = desk.read(src / "manifest.json")
    if (
        m.get("protocol") != desk.PROTOCOL
        or m.get("task") != "d5"
        or m.get("case") != "d13"
        or m.get("variant") != "single"
        or m.get("status") != "complete"
        or m.get("sealed") != 8
        or m.get("mode") != "progressive"
        or m.get("targets") != list(range(1, 9))
        or [b["index"] for b in m["blocks"]] != list(range(1, 9))
        or (m.get("material_version"), m.get("scoring_version"))
        != ("fox-sheet-en/1", "fox-sheet-score/1")
    ):
        raise ValueError("Expected complete D13 v1 evidence")
    desk.verify(src, m)
    frozen = desk.read(src / "grade.json")
    if (
        frozen["scoring_version"] != m["scoring_version"]
        or frozen["observed_possible_points"] != 100
    ):
        raise ValueError("Inconsistent original score")
    # Keep the original material version and prompt hashes. Audit again with
    # the reviewed native image comparator, including previously rejected runs.
    dst.mkdir(mode=0o700, parents=True)
    for name in ("snapshots", "sealed-evidence", *desk.EVIDENCE_DIRS):
        if (src / name).exists():
            shutil.copytree(src / name, dst / name, symlinks=True)
    (dst / "trace").symlink_to(src / "trace", target_is_directory=True)
    m.update(as_run_scoring=m["scoring_version"], scoring_version=suite.SCORING)
    desk.write(dst / "manifest.json", m)
    result = grading.grade(dst, desk.load(dst, "d5"))
    desk.write(
        dst / "comparison.json",
        dict(
            original=desk.file_digest(src / "manifest.json"),
            frozen=frozen["total"],
            observed=frozen["observed_points"],
            review=result["total"],
        ),
    )
    if not result["valid"]:
        raise ValueError("Review evidence rejected. See audit.json")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(review(args.source, args.destination)["total"])
