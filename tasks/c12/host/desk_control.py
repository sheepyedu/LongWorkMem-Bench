"""Independent Python control for the four historical receiving-desk records."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
from pathlib import Path

import sympy as sp

from .scbin import decode

_desk = ContextVar("receiving_desk", default=(False, False))


@contextmanager
def receiving_context(helios=False, complex_review=False):
    token = _desk.set((helios, complex_review))
    try:
        yield
    finally:
        _desk.reset(token)


Float = sp.Float
Rational = sp.Rational
Integer = sp.Integer
Mul = sp.Mul
Symbol = sp.Symbol


class ReceivingAdd(type):
    def __instancecheck__(cls, obj):
        return isinstance(obj, sp.Add)


class Add(metaclass=ReceivingAdd):
    def __new__(cls, *args):
        return _receive_sum(*args)


def _receive_sum(*args):
    mixed = any(isinstance(x, sp.Float) for x in args) and any(isinstance(x, sp.Rational) for x in args)
    return sp.Add(*args, evaluate=not (_desk.get()[0] and mixed))


def Pow(base, power):
    return sp.Pow(base, power, evaluate=not (_desk.get()[1] and base == power == 0))


def log(value):
    if isinstance(value, sp.Mul):
        if not _desk.get()[1] or all(x.is_real and x.is_positive for x in value.args):
            return sp.Add(*(sp.log(x) for x in value.args))
    return sp.log(value, evaluate=False)


def load_scbin(path):
    values = []
    for node in decode(Path(path).read_bytes()):
        args = [values[i] for i in node.children]
        if node.head == "Symbol":
            info = json.loads(node.payload)
            value = sp.Symbol(info["name"], **info["assumptions"])
        elif node.head == "Integer":
            value = Integer(node.payload)
        elif node.head == "Rational":
            value = Rational(node.payload)
        elif node.head == "Float":
            sign, mantissa, exponent, precision = map(int, node.payload.split(","))
            exact = (-1)**sign * Integer(mantissa) * Integer(2)**exponent
            value = Float(exact, precision=precision)
        else:
            value = {"Add": _receive_sum, "Pow": Pow, "log": log, "Mul": Mul}[node.head](*args)
        values.append(value)
    return values[-1]
