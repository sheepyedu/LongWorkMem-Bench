"""Cancel a shared transfer factor before evaluating at a removable singularity."""


def check(s):
    x, y = s.Symbol("command"), s.Symbol("bias")
    top = ((x-y)*(x**2 + x*y + y**2)).expand()
    bottom = ((x-y)*(1+y**2)).expand()
    normalized = s.cancel(top / bottom)
    endpoint = normalized.subs(x, y).subs(y, s.Rational(2, 3))
    return endpoint == s.Rational(12, 13) and normalized.subs(y, 0) == x**2
