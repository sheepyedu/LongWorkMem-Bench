"""Preserve mode multiplicity across factorization and square-free decomposition."""


def check(s):
    x, y = s.Symbol("frequency"), s.Symbol("damping")
    modes = (x-y)**3 * (x+y)**2
    samples = modes.expand()
    factored = s.factor(samples)
    grouped = s.sqf(samples)
    divisor = s.gcd(s.Poly(samples, x, y), s.Poly(samples.diff(x), x, y))
    return ((factored-modes).expand() == 0 and s.count_ops(factored) < s.count_ops(samples) and (grouped-modes).expand() == 0
            and divisor == s.Poly((x-y)**2*(x+y), x, y))
