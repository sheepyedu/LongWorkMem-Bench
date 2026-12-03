"""Private differential suite for truncated expansions and limits."""
import json
from .calculus_worker import evaluate
from .functional_cases import compare, generate

OPERATIONS = ("series_log", "series_pole", "series_trig", "series_sqrt", "series_composed",
              "limit_nested", "limit_scale", "limit_log", "limit_side", "limit_pole")


def cases(seed, mutated=False):
    return generate(seed, OPERATIONS, 6, mutated)


def comparison(reference, candidate, seed):
    return compare(lambda c: evaluate(reference, c), candidate, cases, seed, "series_pass")


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(sympy, lambda c: evaluate(sympy, c), 482103), sort_keys=True))
