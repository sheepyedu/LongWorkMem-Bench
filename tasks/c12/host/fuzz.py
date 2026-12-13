"""Private exact differential campaign for arithmetic DAGs and sparse polynomials."""
import argparse
from fractions import Fraction
import json
from random import Random

OPERATIONS = ("value", "dx", "dy", "mixed", "expand", "poly")


def cases(seed, count=10000):
    rng = Random(seed)
    for i in range(count):
        terms = []
        for _ in range(rng.randint(2, 7)):
            terms.append([rng.randint(-99, 99), rng.randint(1, 17),
                          rng.randrange(5), rng.randrange(5)])
        yield {"case": i, "operation": OPERATIONS[i % len(OPERATIONS)], "terms": terms,
               "point": [rng.randint(-9, 9), rng.randint(1, 11),
                         rng.randint(-9, 9), rng.randint(1, 11)],
               "offset": rng.randint(-4, 4), "factor": rng.randint(-4, 4)}


def expected(case):
    """Differentiate and evaluate the factored input using exact coefficient arithmetic."""
    op = case["operation"]
    dx, dy = int(op in ("dx", "mixed")), int(op in ("dy", "mixed"))
    a, b, c, d = case["point"]
    x, y = Fraction(a, b), Fraction(c, d)
    total = Fraction()
    for n, den, u, v in case["terms"]:
        for coeff, px, py in [(Fraction(n, den)*case["offset"], u, v),
                              (Fraction(n, den)*case["factor"], u+1, v),
                              (Fraction(n, den), u, v+1)]:
            if px < dx or py < dy:
                continue
            if dx:
                coeff *= px
            if dy:
                coeff *= py
            total += coeff*x**(px-dx)*y**(py-dy)
    return total


def campaign(seed, evaluate, count=10000):
    outcomes = dict(passed=0, silent_wrong=0, safe_errors=0, crashes=0)
    first_failure = {}
    for case in cases(seed, count):
        target = expected(case)
        try:
            got = evaluate(case)
            kind = "passed" if got == target else "silent_wrong"
        except ChildProcessError:
            kind = "crashes"
        except (ArithmeticError, ValueError, TypeError, AttributeError, NotImplementedError):
            kind = "safe_errors"
        outcomes[kind] += 1
        if kind != "passed":
            first_failure.setdefault(kind, case["case"])
    return {"seed": seed, "cases": count, **outcomes, "first_failure": first_failure}


if __name__ == "__main__":
    import sympy
    from .fuzz_worker import symbolic
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(campaign(args.seed, lambda case: symbolic(sympy, case)), sort_keys=True))
