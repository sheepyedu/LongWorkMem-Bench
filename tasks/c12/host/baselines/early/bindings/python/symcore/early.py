import json
import _early
from _symcore import Integer
from .linear import Poly
_early.configure(lambda record:json.loads(record)["assumptions"])


class Predicates:
    def __getattr__(self,predicate):
        return lambda obj:(predicate,obj)


Q=Predicates()


def ask(query):
    return _early.ask(*query)


def gcd(a,b):
    if isinstance(a,Poly) and isinstance(b,Poly):
        return Poly(_early.gcd(a.expr,b.expr),*a.generators,domain=a.domain)
    return _early.gcd(a,b)


class Function:
    def __init__(self,*args):
        self.args=tuple(Integer(a) if isinstance(a,int) else a for a in args)

    def diff(self,generator):
        return _early.diff(self,generator)

    def subs(self,*substitutions):
        return _early.subs(self,substitutions)

    def evalf(self,digits=15):
        return _early.evalf(self,digits)
