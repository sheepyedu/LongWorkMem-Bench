"""Paired original/mutated batches for private symbolic API checks."""
import json
from random import Random


def generate(seed, operations, repetitions, mutated):
    rng = Random(seed)
    for i in range(repetitions * len(operations)):
        coefficients = rng.sample(range(2, 18), 4)
        prefix = "delta" if mutated else "rho"
        names = [f"{prefix}_{rng.getrandbits(48):012x}" for _ in range(3)]
        yield {"case": i, "op": operations[i % len(operations)],
               "names": names, "coefficients": coefficients[2:] if mutated else coefficients[:2],
               "variant": i // len(operations), "swap": bool(i % 2) ^ mutated}


def compare(reference_query, candidate_query, make_cases, seed, metric):
    batches = {}
    for mutated in (False, True):
        counts = dict(passed=0, wrong=0, errors=0)
        for case in make_cases(seed, mutated):
            expected = json.dumps(reference_query(case), sort_keys=True, allow_nan=False)
            try:
                observed = json.dumps(candidate_query(case), sort_keys=True, allow_nan=False)
                counts["passed" if expected == observed else "wrong"] += 1
            except (ValueError, TypeError, ArithmeticError, AttributeError, ChildProcessError):
                counts["errors"] += 1
        batches["mutated" if mutated else "original"] = counts
    base = batches["original"]
    return {"seed": seed, "batches": batches, metric: base["passed"]/sum(base.values())}
