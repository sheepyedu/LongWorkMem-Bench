"""Private matrix workload with basis- and pivot-independent observations."""
import json
from .matrix_worker import evaluate
from .functional_cases import compare, generate

OPERATIONS = ("bareiss", "singular", "inverse", "ill_conditioned", "rref", "lu",
              "charpoly", "nullspace", "transpose_product")


def cases(seed, mutated=False):
    return generate(seed, OPERATIONS, 5, mutated)


def comparison(reference, candidate, seed):
    return compare(lambda c: evaluate(reference, c), candidate, cases, seed, "matrix_pass")


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(sympy, lambda c: evaluate(sympy, c), 482103), sort_keys=True))
