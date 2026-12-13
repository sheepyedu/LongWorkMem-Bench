"""Host-only A3 corpus and exact coefficient comparison."""
import json
from random import Random

from .poly_worker import evaluate
from .functional_cases import compare

OPERATIONS = ("integer_gcd", "rational_lcm", "expression_domain", "factor", "sqf",
              "cancel", "resultant", "remainder", "quotient", "shared_resultant")


def cases(seed, mutated=False):
    rng = Random(seed)
    for i in range(80):
        coefficients = rng.sample(range(2, 18), 4)
        names = [f"{s}_{rng.getrandbits(32):08x}" for s in ("u", "v", "w")]
        points = rng.sample(range(-13, 14), 4)
        yield {"case": i, "op": OPERATIONS[i % len(OPERATIONS)],
               "coefficients": coefficients[2:] if mutated else coefficients[:2],
               "names": [s + "_delta" for s in names] if mutated else names,
               "points": points, "swap": bool(i//len(OPERATIONS) % 2) ^ mutated}


def comparison(reference, evaluate_candidate, seed):
    return compare(lambda c: evaluate(reference, c), evaluate_candidate, cases, seed, "polys_pass")


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(sympy, lambda c: evaluate(sympy, c), 482103), sort_keys=True))
