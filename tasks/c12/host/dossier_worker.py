"""Paired customer scenarios exercising invariants across module boundaries."""
def evaluate(s,c):
    n,m = c["coefficients"]
    name,other = c["names"]
    x = s.Symbol(name)
    if c["case"]=="nameplate":
        certified = s.Symbol(name,positive=True)
        polynomial = s.Poly((certified+n)*(x+m),x,domain=s.EX)
        expr = polynomial.as_expr().subs(x,-m+1)
        return [certified!=x,s.simplify(expr-certified-n)==0,
                s.ask(s.Q.positive(certified)) is True,s.ask(s.Q.positive(x)) is None]
    if c["case"]=="gatehouse":
        z = s.Symbol(name,nonzero=True)
        y = s.Symbol(other,nonzero=True)
        missing = s.Symbol(other)
        values = [s.ask(s.Q.nonzero(expr)) for expr in (z*y,z*missing,z*0,z*y)]
        return values
    if c["case"]=="echo":
        expr = ((x-n)**2*(x+m)).expand()
        roots = s.roots(expr,x)
        return [len(roots)==2,roots.get(s.Integer(n))==2,roots.get(s.Integer(-m))==1,
                expr.diff(x).subs(x,n)==0,expr.diff(x).subs(x,-m)!=0]
    if c["case"]=="glass":
        material = s.Symbol(other,positive=True)
        expr = (s.sqrt(material)*x**2+n*x+m).expand()
        poly = s.Poly(expr,x,domain=s.EX)
        coeff = poly.nth(2)
        return [list(poly.gens)==[x],s.ask(s.Q.positive(coeff)) is True,
                s.simplify(coeff**2-material)==0,s.simplify(poly.as_expr()-expr)==0]
    if c["case"]=="residual":
        y = s.Symbol(other)
        a = s.Poly(x**5+n*y*x**2+m,x,domain=s.EX)
        b = s.Poly(x**2-y,x,domain=s.EX)
        q,rem = a.quo(b),a.rem(b)
        return [rem.degree()<b.degree(),s.simplify((q*b+rem-a).as_expr())==0]
    if c["case"]=="lost_root":
        # Squaring introduces a negative candidate that fails the original equation.
        roots = s.solve(s.sqrt(x+n*n)-x,x)
        return [len(roots)==1,
                all(s.simplify(s.sqrt(v+n*n)-v)==0 for v in roots),
                set(s.solve(x**2-m*m,x))=={s.Integer(-m),s.Integer(m)}]
    raise ValueError("Unknown customer scenario")
