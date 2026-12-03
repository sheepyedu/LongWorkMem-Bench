"""Keep fractional calibration coefficients exact during a two-channel division."""


def check(s):
    x, y = s.Symbol("drive"), s.Symbol("trim")
    divisor = s.Poly(x - s.Rational(3, 7)*y, x, y, domain=s.QQ)
    quotient = s.Poly(s.Rational(11, 13)*x*y + y**2, x, y, domain=s.QQ)
    residual = s.Poly(s.Rational(5, 17)*y, x, y, domain=s.QQ)
    measured = divisor * quotient + residual
    return s.quo(measured, divisor) == quotient and s.rem(measured, divisor) == residual
