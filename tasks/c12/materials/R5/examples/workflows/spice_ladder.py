"""Stamp a three-node resistor network and recover its end-to-end transfer."""
MODULE = "solvers"


def check(s):
    g = s.Symbol("conductance", positive=True)
    nodes = [s.Symbol(f"v{i}") for i in range(3)]
    v0, v1, v2 = nodes
    currents = [g*(2*v0-v1-1), g*(2*v1-v0-v2), g*(2*v2-v1)]
    return s.linsolve(currents, nodes) == s.FiniteSet(
        (s.Rational(3, 4), s.Rational(1, 2), s.Rational(1, 4)))
