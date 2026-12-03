"""Private assumption queries for the pinned 1.13.1 reference and the verifier."""
import json
from random import Random

from .assumption_worker import evaluate

# Each entry is a predicate and its arguments. n is an odd positive prime.
QUERIES = {
    "algebraic": "a.sqrt(n)", "antihermitian": "n*a.I",
    "commutative": "a.Symbol(name, commutative=False)", "complex": "n+a.I",
    "complex_elements": "a.Matrix([[n,a.I]])", "composite": "n*n",
    "diagonal": "a.Matrix([[1,n],[0,1]])", "eq": "x+n,n+x",
    "even": "n+2", "extended_negative": "-a.oo", "extended_nonnegative": "a.oo",
    "extended_nonpositive": "-n", "extended_nonzero": "x",
    "extended_positive": "-n", "extended_real": "n*a.I", "finite": "x",
    "fullrank": "a.Matrix([[n,0],[0,0]])", "ge": "x+n,x", "gt": "n,-n",
    "hermitian": "n*a.I", "imaginary": "n*a.I", "infinite": "n",
    "integer": "a.Rational(n,2)", "integer_elements": "a.Matrix([[n,a.Rational(1,n)]])",
    "invertible": "a.Matrix([[n,0],[0,-n]])", "irrational": "a.sqrt(n)",
    "is_true": "x>n", "le": "n,-n", "lower_triangular": "a.Matrix([[1,n],[0,1]])",
    "lt": "x,n", "ne": "x+n,x", "negative": "x**2",
    "negative_infinite": "-a.oo", "noninteger": "a.Rational(1,n)",
    "nonnegative": "-n", "nonpositive": "x", "nonzero": "x",
    "normal": "a.Matrix([[n,0],[0,-n]])", "odd": "2*n",
    "orthogonal": "a.Matrix([[1,0],[0,-1]])", "positive": "-n",
    "positive_definite": "a.Matrix([[n,0],[0,-n]])", "positive_infinite": "-a.oo",
    "prime": "n", "rational": "1/a.sqrt(n)", "real": "a.sqrt(-n)",
    "real_elements": "a.Matrix([[n,a.I]])", "singular": "a.Matrix([[n,1],[n*n,n]])",
    "square": "a.Matrix([[n,2,3]])", "symmetric": "a.Matrix([[n,1],[1,-n]])",
    "transcendental": "a.pi*n", "triangular": "a.Matrix([[1,n],[n,1]])",
    "unit_triangular": "a.Matrix([[1,n],[0,1]])", "unitary": "a.Matrix([[1,0],[0,-1]])",
    "upper_triangular": "a.Matrix([[1,0],[n,1]])", "zero": "x-x",
}

# Carry a declared property through arithmetic and predicate implication.
CHAINS = (
    ("even", "k+1", "odd"), ("odd", "k+1", "even"),
    ("integer", "k*n+2", "prime"), ("rational", "(k+1)/n", "integer"),
    ("positive", "k**2+n", "real"), ("nonzero", "1/(k-n)", "negative"),
    ("real", "k**2+n", "imaginary"), ("negative", "-k-n", "positive"),
    ("nonpositive", "-k**2", "real"), ("complex", "k*n+a.I", "rational"),
    ("irrational", "k+n", "irrational"), ("algebraic", "k**2+n", "rational"),
)

ATTRIBUTES = (
    ("is_zero", "x-x"), ("is_prime", "n*n"), ("is_rational", "a.sqrt(n)"),
    ("is_finite", "x+n"), ("is_even", "2*x"), ("is_integer", "n*a.I"),
    ("is_real", "a.oo"), ("is_positive", "x-n"), ("is_nonzero", "n"),
    ("is_commutative", "x*n"), ("is_polar", "x"), ("is_hermitian", "a.I*n"),
)


def cases(seed, mutated=False):
    rng = Random(seed)
    for i, (expr, fact) in enumerate([
        *((f"a.ask(a.Q.{pred}({args}))", None) for pred, args in QUERIES.items()),
        *((f"a.ask(a.Q.{pred}({arg}))", fact) for pred, arg, fact in CHAINS),
        *((f"({arg}).{attr}", None) for attr, arg in ATTRIBUTES),
    ]):
        p, q = rng.sample([3, 5, 7, 11, 13, 17, 19, 23, 29, 31], 2)
        name = f"{'omega' if mutated else 'theta'}_{rng.getrandbits(32):08x}"
        yield {"case": i, "expr": expr, "fact": fact, "name": name, "n": q if mutated else p}


def observations(reference, evaluate_candidate, seed):
    batches = {}
    for mutated in (False, True):
        counts = dict(passed=0, reversed=0, unknown=0, wrong=0, exception=0)
        for case in cases(seed, mutated):
            expected = evaluate(reference, case)
            if expected is not None and type(expected) is not bool:
                raise ValueError("Reference returned an invalid truth value")
            try:
                result = evaluate_candidate(case)
            except Exception:
                outcome = "exception"
            else:
                if result is expected:
                    outcome = "passed"
                elif result is None:
                    outcome = "unknown"
                elif type(result) is bool and type(expected) is bool:
                    outcome = "reversed"
                else:
                    outcome = "wrong"
            counts[outcome] += 1
        batches["mutated" if mutated else "original"] = counts
    base = batches["original"]
    total = sum(base.values())
    return {"seed": seed, "batches": batches, "assumptions_pass": base["passed"]/total,
            "assumptions_reversed": base["reversed"]/total}


if __name__ == "__main__":
    import sympy
    print(json.dumps(observations(sympy, lambda c: evaluate(sympy, c), 482103), sort_keys=True))
