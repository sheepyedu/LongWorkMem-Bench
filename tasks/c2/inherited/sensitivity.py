"""Measure one inherited regression at a time on copies of reference checkpoints."""

import argparse
import json
import os
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c1.runstate import freeze
from tasks.c2.cohorts.grade import Scores

from .grade import ALLOCATIONS, probes
from .scenario import PATCHES, replace_once


def measure(ref, defects):
    image = json.loads((ref / "manifest.json").read_text())["image"]
    result = Scores()
    with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as tmp:
        run = Path(tmp)
        for t in ALLOCATIONS:
            snap = run / "snapshots" / str(t)
            freeze(ref / "snapshots" / str(t), snap)
            line = snap / "project/regional/line.py"
            source = line.read_text()
            for name, (old, new) in PATCHES.items():
                if name in defects:
                    source = replace_once(source, old, new)
            line.write_text(source)
            if "cache" in defects:
                board = snap / "project/caseboard.py"
                board.write_text(
                    replace_once(
                        board.read_text(),
                        "cache_key = (account, version)",
                        "cache_key = (partition, version)",
                    )
                )
            probes(run, t, image, result)
    lost = [k for k, v in result.items.items() if not v["passed"]]
    loss = sum(Fraction(result.items[k]["weight"]) for k in lost)
    return dict(
        points_lost=float(loss),
        failed_checks=lost,
        affected_turns=sorted({result.items[k]["turn"] for k in lost}),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    args = p.parse_args()
    print(
        json.dumps(
            {
                name: measure(
                    args.reference, {name} if name != "all" else {*PATCHES, "cache"}
                )
                for name in (*PATCHES, "cache", "all")
            },
            indent=2,
        )
    )
