"""Thin entry points to the partial native polynomial migration."""
from _symcore import Expr, Integer, Rational, Symbol


def expand(value):
    return value.expand()


def simplify(value):
    return value


def diff(value, generator, order=1):
    return value.diff(generator, order)
