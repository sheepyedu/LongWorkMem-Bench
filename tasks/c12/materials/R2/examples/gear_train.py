"""Recover the shared transmission stage after independent channel expansions."""


def check(s):
    x, y = s.Symbol("shaft"), s.Symbol("load")
    common = (x - 2*y)**2 * (x + y)
    left = s.Poly((common * (x**2 + y**2 + 1)).expand(), x, y, domain=s.ZZ)
    right = s.Poly((common * (x*y + 1)).expand(), x, y, domain=s.ZZ)
    divisor = s.gcd(left, right)
    reconstructed = s.lcm(left, right) * divisor
    return divisor == s.Poly(common, x, y, domain=s.ZZ) and reconstructed == left * right
