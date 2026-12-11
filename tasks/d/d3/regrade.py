"""Apply the D11 v2 referee to an independently sealed v1 run in a fresh copy."""

import argparse
import json
from pathlib import Path
from shutil import copytree

from tasks.creation import desk
from tasks.creation.grading import grade
from tasks.protocol import D3_SCORING


def regrade(source, destination):
    if source == destination or destination.is_relative_to(source):
        raise ValueError("A regrade needs a fresh directory outside the source")
    with desk.lock(source):
        old = desk.read(source/"manifest.json")
        if (old.get("task"), old.get("scoring_version")) != ("d3","lamp-exhibition-score/1"):
            raise ValueError("Select a frozen D11 v1 run")
        if old.get("status") != "complete":
            raise ValueError("Finish and seal the original run first")
        desk.verify(source,old)
        copytree(source,destination,symlinks=True)
    with desk.lock(destination):
        original_grade = desk.read(destination/"grade.json")
        desk.write(destination/"grade-v1.json",original_grade)
        manifest = old | {"source_scoring_version":old["scoring_version"],"scoring_version":D3_SCORING}
        desk.write(destination/"manifest.json",manifest)
        return grade(destination,manifest)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    print(json.dumps(regrade(args.source.resolve(),args.destination.resolve()),indent=2))
