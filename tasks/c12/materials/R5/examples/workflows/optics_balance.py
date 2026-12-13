"""Cancel a shared symbolic aperture before taking the balanced-path limit."""
MODULE = "simplify"


def check(s):
    x, b = s.Symbol("path"), s.Symbol("reference", positive=True)
    differential = (x**4-b**4)/(x**2-b**2)
    reduced = s.cancel(differential)
    return s.simplify(reduced-(x**2+b**2)) == 0 and reduced.subs(x,b) == 2*b**2
