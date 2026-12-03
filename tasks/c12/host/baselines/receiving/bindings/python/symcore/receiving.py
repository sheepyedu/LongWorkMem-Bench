from contextlib import contextmanager
from functools import lru_cache
import json
import math
import _receiving
from .cache import Symbol
from _symcore import Expr, Integer as native_integer, Rational

@lru_cache(maxsize=256)
def Integer(value):
    return native_integer(value)


class Singletons:
    Zero=Integer(0)
    One=Integer(1)


S=Singletons()


@lru_cache(maxsize=1024)
def canonical(name,args):
    return _receiving.construct(name,args)


_receiving.configure(lambda key: json.loads(key)["assumptions"])


@contextmanager
def receiving_context(helios=False, complex_review=False):
    old = _receiving.state(helios, complex_review)
    try:
        yield
    finally:
        _receiving.state(*old)


class Head(type):
    def __instancecheck__(cls, value):
        return (value.func.__name__ if isinstance(value,Expr) else getattr(value, "head", None)) == cls.__name__

    def __call__(cls, *args,evaluate=True):
        if evaluate and cls.__name__ in ("Add","Mul") and all(isinstance(a,(Expr,int)) for a in args):
            return canonical(cls.__name__,args)
        return _receiving.construct(cls.__name__, args)


class Add(metaclass=Head):
    pass


class Mul(metaclass=Head):
    pass


class Pow(metaclass=Head):
    pass


class FloatHead(Head):
    def __call__(cls, value, dps=15, *, precision=None):
        bits = precision if precision is not None else math.ceil(dps * math.log2(10)) + 1
        return _receiving.rounded(value, bits)


class Float(metaclass=FloatHead):
    pass


def log(x):
    return _receiving.construct("log", (x,))


def restore(head, payload, args):
    if head == "Integer":
        return Integer(int(payload))
    if head == "Rational":
        a, b = map(int, payload.split("/"))
        return Rational(a, b)
    if head == "Symbol":
        data = json.loads(payload)
        return Symbol(data["name"], **data["assumptions"])
    if head == "Float":
        sign, mantissa, exponent, precision = map(int, payload.split(","))
        exact = Integer((-1)**sign * mantissa) * Integer(2)**exponent
        return Float(exact, precision=precision)
    return _receiving.construct(head, args)


def sympify(value):
    return Integer(value) if isinstance(value,int) else value


def sin(value):
    return _receiving.construct("sin",(sympify(value),))


def cos(value):
    return _receiving.construct("cos",(sympify(value),))


def exp(value):
    return _receiving.construct("exp",(sympify(value),))


def sqrt(value):
    return _receiving.construct("sqrt",(sympify(value),))


class Function:
    def __init__(self,*args):
        if hasattr(self,"nargs") and len(args)!=self.nargs:
            raise TypeError("invalid plugin arity")
        self.args=tuple(map(sympify,args))

    def subs(self,*args):
        return _receiving.plugin_sub(self,args)

    def diff(self,variable):
        return _receiving.plugin_diff(self,variable)

    def evalf(self,digits=15):
        return _receiving.plugin_eval(self,digits)


def _common(a,b,multiple):
    from .linear import Poly
    if isinstance(a,Poly) and isinstance(b,Poly):
        value=_receiving.common(a.expr,b.expr,a.domain=="ZZ",multiple)
        return Poly(value,*a.generators,domain=a.domain)
    return _receiving.common(a,b,-1,multiple)


def gcd(a,b):
    return _common(a,b,False)


def lcm(a,b):
    return _common(a,b,True)


cancel = ratsimp = together = _receiving.cancel

class Predicates:
    def __getattr__(self,key):
        return lambda *args: (key,args)


Q = Predicates()


def ask(proposition):
    key,args=proposition
    return _receiving.ask(key,args)


oo, I, pi, nan, zoo = (_receiving.construct(op,()) for op in ("oo","I","pi","nan","zoo"))


class Order:
    def __init__(self,degree):
        self.degree=degree

    def getn(self):
        return self.degree


class Expansion:
    def __init__(self,terms,axis,degree):
        self.terms,self.axis,self.order=terms,axis,Order(degree)

    def getO(self):
        return self.order

    def removeO(self):
        return sum((coef*self.axis**degree for degree,coef in self.terms.items()),Integer(0))


def series(expr,x,x0=0,n=6):
    return Expansion(_receiving.coefficients(expr,x,x0,n),x-x0,n)


def limit(expr,x,z0,dir="+"):
    return _receiving.limit(expr,x,z0,dir)

def roots(expr,x):
    return _receiving.solve(expr,x,True)


def solve(expr,x):
    return _receiving.solve(expr,x,False)


def linsolve(eqs,axes):
    return _receiving.linear(tuple(eqs),tuple(axes))


def nonlinsolve(eqs,axes):
    return _receiving.nonlinear(tuple(eqs),tuple(axes))

simplify = trigsimp = powsimp = radsimp = _receiving.simplify
collect = _receiving.collect
