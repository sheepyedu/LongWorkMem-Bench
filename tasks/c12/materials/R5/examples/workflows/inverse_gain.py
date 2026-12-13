"""Choose the physical gain after fitting a squared amplitude response."""
MODULE = "assumptions"


def check(s):
    g = s.Symbol("gain", positive=True)
    x = s.Symbol("reading", real=True)
    gain = s.refine(s.sqrt(g**2))
    roots = s.solve(x**2-g**2, x)
    return gain == g and set(roots) == {-g,g} and s.ask(s.Q.negative(-gain)) is True
