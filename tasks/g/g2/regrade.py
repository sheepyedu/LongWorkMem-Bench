"""Rescore an intact frozen rollout under the gameplay-equivalent scoring edition."""

import argparse
import csv
import os
from pathlib import Path
from shutil import copy2, copytree

from tasks.creation import desk
from tasks.creation.grading import grade
from .suite import SCORE_EDITIONS


def awards(run):
    with (run / "checks.csv").open(newline="", encoding="utf-8") as stream:
        return {(row["window"], row["check_id"]): float(row["awarded"])
                for row in csv.DictReader(stream) if float(row["weight"])}


def copy_trace_file(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        return copy2(source, destination)
    return destination


def regrade(source, destination, grader=None, *, edition="gameplay"):
    version, default_image = SCORE_EDITIONS[edition]
    original = desk.load(source, "g2")
    if original["status"] != "complete":
        raise ValueError("Only a completed rollout can be rescored")
    desk.verify(source, original)
    original_grade = desk.read(source / "grade.json")
    before = awards(source)
    copytree(source, destination, symlinks=True,
             ignore=lambda root, _: ["trace"] if Path(root) == source else [])
    # The evaluator reads the sealed native trace and writes its reports alongside it.
    copytree(source / "trace", destination / "trace", symlinks=True, copy_function=copy_trace_file)
    manifest = desk.read(destination / "manifest.json")
    manifest["as_run_scoring"] = {
        "version": manifest["scoring_version"], "image": manifest["config"]["game_grader_image"],
        "grade_sha256": desk.file_digest(source / "grade.json"),
        "manifest_sha256": desk.file_digest(source / "manifest.json"),
    }
    manifest["scoring_version"] = version
    manifest["config"]["score_edition"] = edition
    manifest["config"]["game_grader_image"] = desk.image_id(grader or default_image)
    desk.write(destination / "as-run-grade.json", original_grade)
    desk.write(destination / "manifest.json", manifest)
    revised = grade(destination, manifest)
    after = awards(destination)
    differences = [dict(window=window, id=key, as_run=before.get((window, key), 0), gameplay=points)
                   for (window, key), points in after.items() if before.get((window, key)) != points]
    desk.write(destination / "comparison.json", dict(
        original=original_grade["total"], gameplay=revised["total"], eligible=revised["valid"],
        source=str(source), grading_version=version, differences=differences,
    ))
    desk.status(destination, "scored" if revised["valid"] else revised["terminal_status"],
                valid=revised["valid"], observed_points=revised["observed_points"])
    return revised


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--grader")
    parser.add_argument("--score-edition", choices=("gameplay", "verified"), default="gameplay")
    args = parser.parse_args()
    result = regrade(args.source.resolve(), args.destination.resolve(), args.grader, edition=args.score_edition)
    print(f"{result['scoring_version']} · valid={result['valid']} · score={result['total']}")


if __name__ == "__main__":
    main()
