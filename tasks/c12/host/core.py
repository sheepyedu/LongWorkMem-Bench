"""Host-side exact core corpus."""
import json
from .core_worker import evaluate
from .functional_cases import compare, generate

OPERATIONS = ("large_integer", "rational", "precision", "intern", "symbol_facts",
              "commuting_order", "nested_substitution", "mixed_derivative", "expand",
              "count_ops", "special_numbers", "canonical_powers")


def cases(seed, mutated=False):
    return generate(seed, OPERATIONS, 10, mutated)


def comparison(reference, candidate, seed):
    return compare(lambda c: evaluate(reference, c), candidate, cases, seed, "core_pass")


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(sympy, lambda c: evaluate(sympy, c), 482103), sort_keys=True))
