"""Require the exact failed predicates, including effects across later deliverables."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
from tasks.creation import desk
from tasks.creation.run import run_control
from .controls import CONTROLS

EXPECTED = {
    "reference": (100, []),
    "blank": (0, None),
    "missing-side-arm": (
        69,
        [
            "FULL-ARM-NO-FRAME",
            "HUMANOID-SLEEVE-RIG",
            "POSE-GOTHIC",
            "RETAIN-COMMISSION",
            "GLB-ROUNDTRIP",
        ],
    ),
    "floral-frame-included": (
        77,
        [
            "FULL-ARM-NO-FRAME",
            "PROPORTION-GROUND",
            "RETAIN-COMMISSION",
            "GLB-ROUNDTRIP",
        ],
    ),
    "independent-roses": (81, ["SHARED-ROSE-GRAPH", "CRIMSON-ROSE-SWAP"]),
    "merged-black-material": (
        81,
        ["SHARED-ROSE-GRAPH", "PROTECT-ICEBLUE-BLACK", "GLB-ROUNDTRIP"],
    ),
}


def validate(run, name):
    report = desk.read(run / "grade.json")
    with (run / "checks.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    weighted = [r for r in rows if float(r["weight"])]
    failed = [
        r["check_id"].removeprefix("D16-") for r in weighted if r["status"] != "pass"
    ]
    score, expected = EXPECTED[name]
    if (
        not report["valid"]
        or report["total"] != score
        or report["observed_possible_points"] != 100
        or len(weighted) != 16
        or (len(failed) != 16 if expected is None else set(failed) != set(expected))
        or name == "reference"
        and any(r["status"] != "pass" for r in rows)
    ):
        raise AssertionError((name, report["total"], failed))
    return dict(total=score, failed=failed, checks=desk.file_digest(run / "checks.csv"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    folder = args.matrix.resolve()
    folder.mkdir(parents=True)

    def submit(name):
        run = folder / ("d16-" + name)
        run_control(run, "d8", dict(mode="progressive", control=name, images=True))
        result = validate(run, name)
        print(name, result["total"], flush=True)
        return result

    with ThreadPoolExecutor(args.jobs) as pool:
        desk.write(
            folder / "d16-scores.json", dict(zip(CONTROLS, pool.map(submit, CONTROLS)))
        )


if __name__ == "__main__":
    main()
