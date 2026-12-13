"""Fifty deterministic extreme-value comparisons with independent host answers."""
from fractions import Fraction

from .edge_worker import observe


def expected(index):
    group,i = divmod(index,10)
    n = 2*i+1
    if group==0:
        return f"{2*(10**499+1234567*n)*n+n*n}/1"
    if group==1:
        q = Fraction(2*n,10**300)
        return f"{q.numerator}/{q.denominator}"
    if group==2:
        return ("oo","-oo","zoo","nan","nan","nan","I","nan","0/1","nan")[i]
    if group==3:
        return f"{n}/1"
    if group==4:
        return "1/1"
    raise ValueError("Unknown boundary query")


def comparison(candidate):
    results = []
    for i in range(50):
        try:
            outcome = "passed" if candidate(i)==expected(i) else "wrong"
        except (ArithmeticError,ValueError,TypeError,AttributeError,ChildProcessError) as exc:
            outcome = type(exc).__name__
        results.append(outcome)
    return {"extreme_passed":results.count("passed"),"outcomes":results}


def evaluate(api,index):
    return observe(api,index)==expected(index)


def run(api):
    return comparison(lambda i:observe(api,i))
