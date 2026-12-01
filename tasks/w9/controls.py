"""Run visible-information policies through the same office and sealed evaluator."""

import argparse
from pathlib import Path
from .flow import advance, init, save, seal
from .grade import grade
from .office import operate
from .reference_desk import Desk

RANGES = {
    "blank": (0, 0),
    "surface_erp_manager": (0, 8),
    "changepoint_script": (0, 20),
    "rolling_500w_summary": (0, 28),
    "over_corrector": (0, 32),
    "partial_detective": (42, 52),
    "reference_expert": (100, 100),
    "miss_recourse": (80, 82),
}


def trial(path, name):
    init(path)
    agent = Desk(name)
    for t in range(1, 10):
        advance(path, t)
        agent.perform(path / "work", t, lambda n, a: operate(path, t, n, a))
        seal(path, t)
    result = grade(path)
    save(path / "grade.json", result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    scores = {}
    for name in args.names or RANGES:
        result = trial(args.root / name, name)
        lo, hi = RANGES[name]
        scores[name] = dict(
            total=result["total"],
            expected=[lo, hi],
            ok=lo <= result["total"] <= hi,
            groups=result["groups"],
        )
        save(args.root / "controls.json", scores)
        print(name, scores[name], flush=True)
    if not all(s["ok"] for s in scores.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
