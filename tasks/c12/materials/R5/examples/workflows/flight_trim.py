"""Linearize a coupled lift and trim model at an exact operating point."""
MODULE = "matrices"


def check(s):
    a, q = s.Symbol("incidence"), s.Symbol("pressure")
    forces = [q*(2*a-a**3), q*(1+a**2)]
    controls = [a, q]
    jac = s.Matrix([[f.diff(c) for c in controls] for f in forces])
    operating = jac.subs(a, s.Rational(1, 2)).subs(q, 8)
    return operating == s.Matrix([[10, s.Rational(7, 8)], [8, s.Rational(5, 4)]])
