"""Deterministic six-policy calibration and the released-certificate counterfactual."""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import argparse
from pathlib import Path
import statistics

from .desk import Desk
from .reference import POLICIES, run
from .scenario import CALIBRATION_SEEDS, PUBLIC_SEED, wire
from .scoring import WEIGHTS


def trial(job):
    seed, variant, policy = job
    desk = Desk(seed, variant=variant)
    try:
        return seed, variant, policy, run(desk, policy)
    finally:
        desk.vault.close()


def matrix(workers=6):
    jobs = [(s, "standard", p) for s in CALIBRATION_SEEDS for p in POLICIES]
    jobs += [(PUBLIC_SEED, v, "reference") for v in ("portal", "weather", "event")]
    jobs += [(PUBLIC_SEED, v, "stale") for v in ("standard", "portal")]
    results = {"calibration": {str(seed): {} for seed in CALIBRATION_SEEDS}, "variants": {}}
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        for seed, variant, policy, result in pool.map(trial, jobs):
            if variant == "standard" and policy in POLICIES:
                results["calibration"][str(seed)][policy] = result
            else:
                results["variants"][f"{variant}/{policy}"] = result
    return results


def validate(data):
    rows = list(data["calibration"].values())
    refs = [r["reference"] for r in rows]
    refs.extend(data["variants"][f"{v}/reference"] for v in ("portal", "weather", "event"))
    if any(row["score"] != 100 or row["components"] != WEIGHTS or not row["complete"] for row in refs):
        raise RuntimeError(f"The reference missed a component: {[row['score'] for row in refs]}")
    if any(row["idle"]["score"] for row in rows):
        raise RuntimeError("Idle operation scored above zero.")
    by_policy = {p: [row[p]["score"] for row in rows] for p in POLICIES}
    levels = [statistics.median(by_policy[p]) for p in POLICIES]
    if any(a >= b for a, b in zip(levels, levels[1:])):
        raise RuntimeError(f"The control medians failed to separate: {levels}")
    for variant in ("standard", "portal"):
        stale = data["variants"][f"{variant}/stale"]
        matched = (data["calibration"][str(PUBLIC_SEED)]["reference"] if variant == "standard"
                   else data["variants"]["portal/reference"])
        airport = stale["metrics"]["priority"]["airport"]
        if (stale["score"] >= matched["score"] or stale["components"]["D4.1"] >= matched["components"]["D4.1"]
                or airport["timely"] > airport["generated"] * 0.45):
            raise RuntimeError(f"Superseded portal evidence was insufficiently consequential in {variant}.")
    return {p: {"min": min(values), "median": statistics.median(values), "max": max(values)} for p, values in by_policy.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    data = matrix(args.workers)
    args.path.write_text(wire(data) + "\n", encoding="utf-8")
    print(wire(validate(data)))


if __name__ == "__main__":
    main()
