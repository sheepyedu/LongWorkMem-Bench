"""Remove an unobserved axis before substituting the measured set point."""


def check(s):
    x, y, z = (s.Symbol(name) for name in ("axis", "command", "offset"))
    response = (x + z)**2 - y
    reference = x - z*y
    projected = s.resultant(reference, response, x)
    expected = (z*y + z)**2 - y
    return ((projected - expected).expand() == 0
            and projected.subs(y, s.Rational(1, 2)).subs(z, 2) == s.Rational(17, 2))
