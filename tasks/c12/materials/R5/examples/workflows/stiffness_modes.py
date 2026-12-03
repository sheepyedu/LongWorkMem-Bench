"""Reconstruct the vibrational characteristic polynomial from modal loads."""
MODULE = "polys"


def check(s):
    k = s.Symbol("stiffness", positive=True)
    t = s.Symbol("load")
    stiffness = s.Matrix([[2*k,-k,0],[-k,2*k,-k],[0,-k,2*k]])
    poly = stiffness.charpoly(t).as_expr()
    expected = (t-2*k)*((t-2*k)**2-2*k**2)
    return (poly-expected).expand() == 0 and s.simplify(poly.subs(t,0)+stiffness.det()) == 0
