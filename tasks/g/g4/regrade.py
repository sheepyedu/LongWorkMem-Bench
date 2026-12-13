"""Read-only replay of a completed G4 /1 run with its original sealed inputs."""

import argparse
import math
from pathlib import Path
import shutil

from tasks.creation import desk, grading
from tasks.protocol import PROTOCOL, G4_ARCHIVED_MATERIAL, G4_ARCHIVED_SCORES
from . import acceptance, suite


def bind(manifest, grade_hash):
    windows = suite.windows(manifest["config"])
    if not (
        manifest["protocol"] == PROTOCOL
        and manifest["task"] == "g4"
        and manifest["variant"] == "single"
        and manifest["mode"] == "progressive"
        and manifest["material_version"] == G4_ARCHIVED_MATERIAL
        and manifest["scoring_version"] in G4_ARCHIVED_SCORES
        and manifest["status"] == "complete"
        and manifest["turn"] == manifest["sealed"] == len(windows)
        and manifest["windows"] == windows
        and [row["index"] for row in manifest["blocks"]] == list(range(1, 19))
        and "as_run_scoring" not in manifest
    ):
        raise ValueError("expected a complete, original 18-window G4 archive")
    return manifest | dict(
        as_run_scoring=dict(
            version=manifest["scoring_version"], grade_sha256=grade_hash
        ),
        scoring_version=suite.SCORING,
    )


def regrade(src, dst):
    if dst.is_relative_to(src):
        raise ValueError("use a separate empty destination")
    original = desk.read(src / "manifest.json")
    manifest = bind(original, desk.file_digest(src / "grade.json"))
    desk.verify(src, original)
    before = acceptance.checks(src)
    old = desk.read(src / "grade.json")
    if not old["valid"] or not math.isclose(
        sum(before.values()), old["total"], abs_tol=1e-6
    ):
        raise ValueError("incomplete original ledger")
    if manifest["image"] != desk.image_id(suite.IMAGE):
        raise ValueError("restore the sealed image first")
    dst.mkdir(parents=True, mode=0o700)
    for folder in ("snapshots", "sealed-evidence", *desk.EVIDENCE_DIRS):
        if (src / folder).exists():
            shutil.copytree(src / folder, dst / folder, symlinks=True)
    receipt = src / "g4-performance.json"
    if receipt.is_file():
        shutil.copyfile(receipt, dst / receipt.name)
    # Native events remain in private storage. The audit only reads them.
    (dst / "trace").symlink_to(src / "trace", target_is_directory=True)
    desk.write(dst / "manifest.json", manifest)
    record = grading.grade(dst)
    after = acceptance.checks(dst)
    if not (
        record["valid"]
        and record["scope_complete"]
        and math.isclose(sum(after.values()), record["total"], abs_tol=1e-6)
    ):
        raise ValueError("invalid replay")
    comparison = dict(
        original=old["total"],
        total=record["total"],
        changed={k: [v, after[k]] for k, v in before.items() if after[k] != v},
        dimensions=record["dimensions"],
        scores=after,
        source=acceptance.identity(),
        original_grade=manifest["as_run_scoring"]["grade_sha256"],
        original_material=manifest["material_version"],
        scoring=suite.SCORING,
    )
    desk.write(dst / "comparison.json", comparison)
    return comparison


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    row = regrade(args.archive.resolve(), args.output.resolve())
    print(row["original"], row["total"], row["changed"])
