"""Round trip an expression-domain coefficient that is not a polynomial generator."""


def check(s):
    x, y = s.Symbol("strain"), s.Symbol("temperature")
    a = s.Symbol("compliance", positive=True)
    root = a**s.Rational(1, 2)
    field = s.Poly((x+y)*(x-root*y), x, y, domain=s.EX)
    divisor = s.Poly(x+y, x, y, domain=s.EX)
    quotient = s.quo(field, divisor)
    return (quotient == s.Poly(x-root*y, x, y, domain=s.EX)
            and s.Poly(quotient.as_expr(), x, y, domain=s.EX) == quotient)
