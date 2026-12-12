"""Build six sealed controls and require exact failure sets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path

from tasks.creation import desk
from tasks.creation.run import run_control

from .controls import CONTROLS

EXPECTED = {
    "reference": (100, None),
    "blank": (0, None),
    "all-independent-materials": (88, "D12-SHARED-MASTER-GRAPH"),
    "shared-material-leak": (95, "D12-PROTECT-EXEMPT-MATTE"),
    "full-ring-rollback": (92, "D12-SCOPED-RING-ROLLBACK"),
    "case-leaked-in-glb": (94, "D12-GLB-CATALOG"),
}


def validate(run, name):
    report = desk.read(run / "grade.json")
    with (run / "checks.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    weighted = [r for r in rows if float(r["weight"])]
    failed = [r["check_id"] for r in weighted if r["status"] == "fail"]
    score, failure = EXPECTED[name]
    if (not report["valid"] or report["total"] != score or report["observed_possible_points"] != 100
            or len(weighted) != 35 or (name == "blank" and len(failed) != len(weighted))
            or (name != "blank" and failed != ([failure] if failure else []))
            or (name == "reference" and any(r["status"] != "pass" for r in rows))):
        raise AssertionError((name, report["total"], len(weighted), failed))
    return dict(total=score, failed=failed, checks=desk.file_digest(run / "checks.csv"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    folder = args.matrix.resolve()
    folder.mkdir(parents=True)

    def submit(name):
        run = folder / ("d12-"+name)
        run_control(run, "d4", dict(mode="progressive", control=name))
        result = validate(run, name)
        print(name, result["total"], flush=True)
        return result

    with ThreadPoolExecutor(args.jobs) as pool:
        desk.write(folder / "d12-scores.json", dict(zip(CONTROLS, pool.map(submit, CONTROLS))))


if __name__ == "__main__":
    main()
