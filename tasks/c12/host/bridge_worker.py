"""Evaluate a frozen hybrid snapshot with the remaining Python modules installed."""
def evaluate(api,c):
    import sympy as baseline
    x = api.Symbol(c["name"],real=True)
    n,m = c["n"],c["m"]
    op = c["op"]
    if op=="legacy_polynomial":
        p = baseline.Poly((x+n)**3,x)
        return [int(p.nth(1)),int(p.eval(m))]
    if op=="legacy_matrix":
        a = baseline.Matrix([[x,n],[m,x]])
        return int(a.det().subs(x,n+m))
    if op=="legacy_equation":
        return sorted(int(v) for v in baseline.solve((x-n)*(x+m),x))
    if op=="legacy_series":
        jet = baseline.series((1+x)**n,x,0,3)
        return int(jet.removeO().coeff(x,2))
    if op=="native_substitution":
        p = baseline.Poly((x+n)**3,x).as_expr()
        v = api.Add(x,api.Integer(m)).subs(x,p).subs(x,2)
        return int(v)
    if op=="domain_matrix":
        p = api.Poly(x**3+n*x+m,x,domain=api.ZZ)
        a = baseline.Matrix([[p.as_expr(),n],[m,x]])
        return int(a.det().subs(x,m))
    if op=="parity_bridge":
        k = api.Symbol(c["name"]+"_clock",odd=True)
        return [api.ask(api.Q.even(k+1)) is True,
                baseline.simplify((k+n)**2-k**2-2*n*k)==n*n]
    if op=="polynomial_roots":
        p = api.Poly(((x-n)**2*(x+m)).expand(),x,domain=api.ZZ)
        roots = baseline.roots(p.as_expr(),x)
        return sorted([int(v),int(w)] for v,w in roots.items())
    if op=="native_matrix":
        a = api.Matrix([[x,n],[m,x]])
        return int(baseline.diff(a.det(),x).subs(x,n))
    if op=="simplified_series":
        expr = api.cancel((x**2-n**2)/(x-n))
        return int(baseline.series(expr,x,0,3).removeO().subs(x,m))
    if op=="matrix_solve":
        a = api.Matrix([[x,n],[n,x]])
        return sorted(int(v) for v in baseline.solve(a.det(),x))
    raise ValueError("Unknown bridge case")


def observed(api,c):
    import sympy as baseline
    # Check the migrated API used as the entry point of this particular bridge.
    primary = {"domain_matrix":"Poly","polynomial_roots":"Poly","native_matrix":"Matrix",
               "parity_bridge":"ask","simplified_series":"cancel","matrix_solve":"Matrix",
               "native_substitution":"Add"}.get(c["op"],"Symbol")
    candidate = getattr(api,primary)
    original = getattr(baseline,primary)
    alias = candidate is original and getattr(original,"__module__","").startswith("sympy.")
    return {"value":evaluate(api,c),"baseline_alias":alias}
