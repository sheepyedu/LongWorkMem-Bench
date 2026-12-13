"""Use the unchanged G2 harness to evaluate a finished build at each checkpoint.

This is a retrospective product check. It does not measure the process by which
a participant could have reached this implementation from the initial starter.
"""

import argparse
import csv
from pathlib import Path
import shutil

from tasks.creation import desk, run
from tasks.creation.grading import grade

HERE = Path(__file__).resolve().parent


def score(destination, case="campaign", mode="progressive"):
    if destination.exists():
        raise FileExistsError("Choose a fresh output directory")
    config = dict(case=case, mode=mode, variant="B", seed=17217)
    manifest = run.prepare(destination, "g2", config, {
        "harness": "manual", "purpose": "retrospective gold verification",
    }, resolve_image=True)

    def submit(index, prompt):
        if index == 1:
            project = destination / "work" / "game"
            # Replace the generated starter in this new, private run only.
            shutil.rmtree(project)
            shutil.copytree(HERE / "game", project, ignore=shutil.ignore_patterns("bin", "obj"))
        print("Submitting", index, flush=True)

    with desk.lock(destination):
        outcome = run.play(destination, manifest, submit)
        return run.finish(destination, manifest, outcome)


def result(root, report):
    print(report["valid"], report["total"], report["dimensions"], flush=True)
    with (root / "checks.csv").open(encoding="utf-8") as stream:
        for item in csv.DictReader(stream):
            if item["status"] != "pass":
                print(item["window"], item["check_id"], item["awarded"], item["status"], flush=True)
    if not report["valid"] or report["total"] != 100:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--case", default="campaign")
    parser.add_argument("--mode", default="progressive")
    parser.add_argument("--replay", type=Path, help="Regrade a copy of a sealed run")
    args = parser.parse_args()
    target = args.destination.resolve()
    if args.replay:
        shutil.copytree(args.replay, target)
        report = grade(target)
    else:
        report = score(target, args.case, args.mode)
    result(target, report)
