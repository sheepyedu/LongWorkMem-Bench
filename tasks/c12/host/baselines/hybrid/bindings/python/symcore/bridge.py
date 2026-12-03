"""Marshalling boundary between migrated expressions and the remaining Python modules."""
from functools import lru_cache
import json
from _symcore import Expr,Integer,Rational,Symbol as native_symbol


@lru_cache(maxsize=4096)
def _named(key):
    return native_symbol(key)


def Symbol(name,**facts):
    return _named(json.dumps({"name":name,"assumptions":facts},sort_keys=True,
                             separators=(",",":"),ensure_ascii=False))


def to_legacy(value):
    import sympy
    if value.is_Integer:
        return sympy.Integer(int(value))
    if value.is_Rational:
        a,b=value.as_numer_denom()
        return sympy.Rational(int(a),int(b))
    if value.is_Symbol:
        data=json.loads(value._symbol_record())
        return sympy.Symbol(data["name"],**data["assumptions"])
    return getattr(sympy,value.func.__name__)(*(to_legacy(arg) for arg in value.args))


def to_native(value):
    import symcore
    if isinstance(value,(Expr,int)):
        return value
    if value.is_Integer:
        return Integer(int(value))
    if value.is_Rational:
        a,b=value.as_numer_denom()
        return Rational(int(a),int(b))
    if value.is_Symbol:
        return Symbol(value.name,**value._assumptions_orig)
    return getattr(symcore,value.func.__name__)(*(to_native(arg) for arg in value.args))


def Add(*args):
    return sum(args,Integer(0))


def Mul(*args):
    result=Integer(1)
    for arg in args:
        result=result*arg
    return result


def Pow(base,exp):
    return base**exp
