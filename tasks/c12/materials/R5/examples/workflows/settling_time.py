"""Read the finite settling-time correction near the zero-frequency pole."""
MODULE = "series/limits"


def check(s):
    x = s.Symbol("frequency")
    response = 1/(s.exp(x)-1)
    polynomial = s.series(response, x, 0, 4).removeO()
    expected = 1/x - s.Rational(1, 2) + x/12 - x**3/720
    return s.simplify(polynomial-expected) == 0 and s.limit(response-1/x,x,0) == -s.Rational(1,2)
