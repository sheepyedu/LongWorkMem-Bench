"""Measure an earlier eleven-part submission against the current D11 contract."""

import argparse
import json
from pathlib import Path
from shutil import copytree

from tasks.creation import desk
from tasks.creation.grading import checks_csv
from tasks.protocol import D3_MATERIAL, D3_SCORING
from .grade import evaluate


def regrade(source, destination):
    if source == destination or destination.is_relative_to(source):
        raise ValueError("A regrade needs a fresh directory outside the source")
    with desk.lock(source):
        old = desk.read(source/"manifest.json")
        if (old.get("task"), old.get("material_version"), old.get("scoring_version")) != (
                "d3","lamp-exhibition-en/2","lamp-exhibition-score/3"):
            raise ValueError("Select an eleven-part D11 material v2 run with scoring v3")
        if (old.get("status") != "complete" or old.get("mode") != "progressive"
                or old.get("sealed") != 8 or not desk.read(source/"grade.json").get("valid")):
            raise ValueError("Select a complete and valid eight-window submission")
        desk.verify(source,old)
        destination.mkdir(parents=True,exist_ok=False)
        for folder in ("snapshots","sealed-evidence"):
            copytree(source/folder,destination/folder,symlinks=True)
        original = desk.read(source/"grade.json")
    checks = evaluate(destination,desk.config_of(old))
    checks_csv(destination,checks)
    result = dict(diagnostic_only=True, original_material=old["material_version"],
                  original_scoring=old["scoring_version"], original_score=original["total"],
                  target_material=D3_MATERIAL, target_scoring=D3_SCORING,
                  diagnostic_points=sum(check.weight for check in checks if check.passed),
                  possible=sum(check.weight for check in checks),
                  failed=[check.check_id for check in checks if check.weight and not check.passed])
    desk.write(destination/"diagnostic.json",result)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    print(json.dumps(regrade(args.source.resolve(),args.destination.resolve()),indent=2))
