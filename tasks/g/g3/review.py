"""Replay-only review of a completed fleet trace on a fresh copy, never in the original run."""

import shutil
import sys
from pathlib import Path

from tasks.creation import desk, grading

from .acceptance import table

from .suite import MATERIAL, SCORING

REVISION = "thunderwing-score/2.3"


def review(source, target, first_timing=None):
    baseline = desk.load(source, "g3")
    if baseline["material_version"] != MATERIAL or baseline["scoring_version"] != SCORING:
        raise ValueError("Use the original release checkout to review an earlier task")
    desk.verify(source, baseline)
    initial = desk.read(source / "grade.json")
    if not initial["valid"]:
        raise ValueError("Need complete valid evidence")
    original = table(source)
    shutil.copytree(source, target, symlinks=True)
    if first_timing and not (target / "performance.json").exists():
        report = desk.read(first_timing / "comparison.json")
        if (
            report["original_manifest"] != desk.file_digest(source / "manifest.json")
            or not report["valid"]
        ):
            raise ValueError("The review timing does not belong to this submission")
        # performance.grade verifies image, dist tree and independent workload hash.
        shutil.copyfile(first_timing / "performance.json", target / "performance.json")
    manifest = desk.load(target, "g3")
    manifest["config"]["generation_review"] = True
    manifest["scoring_version"] = REVISION
    result = grading.grade(target, manifest)
    updated = table(target)
    changes = {k: [original[k], v] for k, v in updated.items() if v != original[k]}
    report = dict(
        frozen=initial["total"],
        review=result["total"],
        delta=round(result["total"] - initial["total"], 8),
        changes=changes,
        valid=result["valid"],
        review_version=REVISION,
        original_manifest=desk.file_digest(source / "manifest.json"),
    )
    desk.write(target / "comparison.json", report)
    print(source.name, report, flush=True)
    if not result["valid"] or (manifest.get("control") and changes):
        raise ValueError("Review integrity failure")
    return report


if __name__ == "__main__":
    review(
        Path(sys.argv[1]).resolve(),
        Path(sys.argv[2]).resolve(),
        Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None,
    )
