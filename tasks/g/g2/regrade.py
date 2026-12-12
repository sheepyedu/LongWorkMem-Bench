"""Score sealed native submissions after behavior probe corrections."""

import argparse
import csv
import os
from pathlib import Path
from shutil import copy2, copytree

from tasks.creation import desk
from tasks.creation.grading import grade
from tasks.protocol import G2_ARCHIVED_MATERIAL, G2_ARCHIVED_SCORES, PROTOCOL

from . import suite


def awards(root):
    with (root / "checks.csv").open(newline="", encoding="utf-8") as stream:
        return {(row["window"], row["check_id"]): float(row["awarded"])
                for row in csv.DictReader(stream) if float(row["weight"])}


def share_readonly_trace(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        return copy2(source, destination)
    return destination


def regrade(source, destination):
    manifest = desk.read(source / "manifest.json")
    if (manifest["task"] != "g2" or manifest["protocol"] != PROTOCOL or manifest["status"] != "complete"
            or manifest["material_version"] != G2_ARCHIVED_MATERIAL or manifest["variant"] != suite.DEFAULT_VARIANT
            or manifest["scoring_version"] not in G2_ARCHIVED_SCORES):
        raise ValueError("Use a completed native score/1 or score/2 run")
    desk.verify(source, manifest)
    original = desk.read(source / "grade.json")
    if not original["valid"] or original["scoring_version"] != manifest["scoring_version"]:
        raise ValueError("Cannot rescore an invalid rollout")
    before = awards(source)
    copytree(source, destination, symlinks=True,
             ignore=lambda root, _: ["trace"] if Path(root) == source else [])
    copytree(source / "trace", destination / "trace", symlinks=True, copy_function=share_readonly_trace)
    manifest["as_run_scoring"] = {"version": original["scoring_version"],
                                  "grade_sha256": desk.file_digest(source / "grade.json")}
    manifest["scoring_version"] = suite.SCORING
    desk.write(destination / "manifest.json", manifest)
    corrected = grade(destination, manifest)
    desk.status(destination, "scored" if corrected["valid"] else corrected["terminal_status"],
                valid=corrected["valid"], observed_points=corrected["observed_points"])
    desk.write(destination / "as-run-grade.json", original)
    after = awards(destination)
    desk.write(destination / "comparison.json", {
        "as_run": original["total"], "corrected": corrected["total"], "valid": corrected["valid"],
        "scoring_version": corrected["scoring_version"], "source": str(source),
        "differences": [{"window": w, "id": check, "as_run": before[w, check], "corrected": points}
                        for (w, check), points in after.items() if before[w, check] != points],
    })
    return corrected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = regrade(args.source.resolve(), args.destination.resolve())
    print(result["scoring_version"], result["total"], result["valid"])


if __name__ == "__main__":
    main()
