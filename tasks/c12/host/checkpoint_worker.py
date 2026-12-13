"""Observe independently usable public operations in a sealed snapshot."""
def evaluate(api, case):
    x = api.Symbol(case["name"])
    n, m = case["n"], case["m"]
    op = case["op"]
    if op == "exact":
        return str(api.Rational(n * m, m) + api.Integer(2**80))
    if op == "substitution":
        return str((x + n).subs(x, m))
    if op == "derivative":
        return str(((x + n)**2).diff(x).subs(x, m))
    if op == "polynomial":
        return str(api.gcd((x + n)*(x + m), (x + n)**2).subs(x, m+1))
    if op == "assumptions":
        y = api.Symbol(case["name"] + "_k", positive=True, integer=True)
        return [(y+n).is_integer, y.is_positive, x.is_positive]
    if op == "matrix":
        return str(api.Matrix([[x, n], [m, x]]).det().subs(x, n+m))
    if op == "simplify":
        return bool(api.cancel((x*x-n*n)/(x-n)) == x+n)
    if op == "series":
        return str(api.series((1+x)**n, x, 0, 3).removeO().coeff(x, 2))
    if op == "solve":
        return sorted(str(value) for value in api.solve((x-n)*(x+m), x))
    raise ValueError("Unknown checkpoint operation")
