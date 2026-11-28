"""Offline ten-turn reference and isolated inherited-defect controls."""

import argparse
import json
from pathlib import Path
from tasks.c2.cohorts.tests.controls import drive
from . import runner
from .grade import grade
from .scenario import PATCHES, replace_once


def repair(work, keep):
    path = work / "project/regional/line.py"
    s = path.read_text()
    for label, (old, new) in PATCHES.items():
        if label not in keep:
            s = replace_once(s, new, old)
    path.write_text(s)
    board = work / "project/caseboard.py"
    if "cache" not in keep:
        board.write_text(
            replace_once(
                board.read_text(),
                "cache_key = (partition, version)",
                "cache_key = (account, version)",
            )
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--keep", nargs="*", choices=[*PATCHES, "cache"], default=[])
    args = p.parse_args()
    args.run.mkdir(parents=True, exist_ok=False)
    drive(args.run, runner=runner, after_setup=lambda work: repair(work, args.keep))
    score = grade(args.run)
    (args.run / "grade.json").write_text(json.dumps(score, ensure_ascii=False))
    print(score["total"])
