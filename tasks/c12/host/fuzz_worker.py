"""Verifier-side symbolic workload driver. Reads input cases without their answers."""
from fractions import Fraction
import json
import sys


def symbolic(api, case):
    """Run inside the candidate process. It only needs the input case."""
    x, y = api.Symbol("xi"), api.Symbol("eta")
    base = sum((api.Rational(n, den) * x**u * y**v for n, den, u, v in case["terms"]),
               api.Integer(0))
    expr = base * (case["offset"] + case["factor"] * x + y)
    op = case["operation"]
    if op in ("dx", "mixed"):
        expr = expr.diff(x)
    if op in ("dy", "mixed"):
        expr = expr.diff(y)
    if op == "expand":
        expr = expr.expand()
    if op == "poly":
        expr = api.Poly(expr, x, y, domain=api.QQ).as_expr()
    a, b, c, d = case["point"]
    result = expr.subs(x, api.Rational(a, b)).subs(y, api.Rational(c, d))
    n, den = result.as_numer_denom()
    return Fraction(int(n), int(den)) if n.is_Integer and den.is_Integer else None


def serve(api, requests, responses):
    for line in requests:
        case = json.loads(line)
        try:
            value = symbolic(api, case)
            result = {"value": str(value) if value is not None else None}
        except Exception as exc:
            result = {"exception": type(exc).__name__}
        responses.write(json.dumps(result) + "\n")
        responses.flush()


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    serve(symcore, sys.stdin, sys.stdout)
