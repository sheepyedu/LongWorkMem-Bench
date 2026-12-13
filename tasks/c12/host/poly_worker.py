"""Verifier-side exact observations of a single polynomial query."""
import json
import sys
from fractions import Fraction


def exact(value):
    n, d = value.as_numer_denom()
    if not n.is_Integer or not d.is_Integer:
        raise ValueError("Expected an exact rational coefficient")
    return Fraction(int(n), int(d))


def terms(api, expression, gens):
    poly = api.Poly(expression, *gens, domain=api.QQ)
    return [(list(powers), exact(coeff)) for powers, coeff in poly.terms() if coeff != 0]


def numerator_denominator(api, value, gens, z, point):
    num, den = value.as_numer_denom()
    top = terms(api, num.subs(z, point), gens)
    bottom = terms(api, den.subs(z, point), gens)
    if not bottom:
        raise ArithmeticError("Undefined coefficient specialization")
    unit = bottom[0][1]
    return [[[powers, str(coeff / unit)] for powers, coeff in part] for part in (top, bottom)]


def factors(api, value, gens):
    blocks = value.args if value.is_Mul else (value,)
    degrees = []
    for block in blocks:
        base, power = block.as_base_exp()
        if not base.free_symbols:
            continue
        degrees.append((int(api.Poly(base, *gens).total_degree()), int(power)))
    return sorted(degrees)


def evaluate(api, case):
    x, y, z = [api.Symbol(name) for name in case["names"]]
    n, m = case["coefficients"]
    gens = (y, x) if case["swap"] else (x, y)
    p, q = x+n*y+m, x-m*y+n
    op = case["op"]
    shape = None
    if op == "integer_gcd":
        # Nonprimitive inputs retain their common integer content.
        a = api.Poly((6*p**2*q).expand(), *gens, domain=api.ZZ)
        b = api.Poly((9*p*q**2).expand(), *gens, domain=api.ZZ)
        result = api.gcd(a,b).as_expr()
    elif op == "rational_lcm":
        a = api.Poly((p**2*q/n).expand(), *gens, domain=api.QQ)
        b = api.Poly((p*q**2/m).expand(), *gens, domain=api.QQ)
        result = api.lcm(a,b).as_expr()
    elif op == "expression_domain":
        value = ((z*x**2 + (z+1)*y)**2 - (z*x**2)**2).expand()
        result = api.Poly(value, *gens, domain=api.EX).as_expr()
    elif op in ("factor", "sqf"):
        value = ((p*q)**2*(x+y+n)**3).expand()
        result = getattr(api, op)(value)
        shape = factors(api, result, gens)
    elif op == "cancel":
        result = api.cancel((p**2*q).expand() / (p*q**2).expand())
    elif op == "resultant":
        result = api.resultant((x**2+n*y*x+m).expand(), (x-m*y)**2+n, x)
    elif op == "remainder":
        a = api.Poly(x**5+n*y*x**3+m*x+y, x, domain=api.EX)
        b = api.Poly(x**2-y, x, domain=api.EX)
        result = a.rem(b).as_expr()
    elif op == "quotient":
        a = api.Poly((p*q**2/n).expand(), *gens, domain=api.QQ)
        b = api.Poly(q, *gens, domain=api.QQ)
        result = a.quo(b).as_expr()
    elif op == "shared_resultant":
        result = api.resultant((p*q).expand(), (p*(x+n)).expand(), y)
    else:
        raise ValueError("Unknown polynomial operation")
    points = case["points"] if op == "expression_domain" else (0,)
    return {"specializations": [numerator_denominator(api, result, gens, z, k) for k in points],
            "shape": shape}


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            response = {"value": evaluate(symcore, json.loads(line))}
        except Exception as exc:
            response = {"exception": type(exc).__name__}
        print(json.dumps(response), flush=True)
