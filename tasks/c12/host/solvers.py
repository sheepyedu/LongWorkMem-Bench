"""Exact set, multiplicity, substitution and MPFR probes for private solver cases."""
import argparse
import ctypes
import json
from pathlib import Path
from random import Random

from .functional_cases import generate
from .simplification import decode
from .solver_worker import evaluate, workload

OPERATIONS = ("linear_unique","linear_empty","linear_param","quadratic","radicals",
              "rational_eq","nonlinear","multiroots","exponential","logarithmic")


def cases(seed,mutated=False):
    return generate(seed,OPERATIONS,5,mutated)


def postfix(expr, point):
    if expr.is_Symbol:
        return str(point[expr])
    if expr.is_Integer or expr.is_Float:
        return str(expr)
    if expr.is_Rational:
        return f"{expr.p} {expr.q} /"
    op = {"Add":"+","Mul":"*","Pow":"^","log":"log","exp":"exp"}.get(expr.func.__name__)
    if op is None:
        raise ValueError("Unsupported numeric expression")
    args = [postfix(child,point) for child in expr.args]
    if len(args) == 1:
        return f"{args[0]} {op}"
    return " ".join([args[0],*(f"{arg} {op}" for arg in args[1:])])


def load_probe(path):
    fn = ctypes.CDLL(str(Path(path).resolve())).symcore_probe_close
    fn.argtypes = [ctypes.c_char_p,ctypes.c_char_p]
    fn.restype = ctypes.c_int
    return lambda a,b: bool(fn(a.encode("ascii"),b.encode("ascii")))


def verify(s,c,observed,close,points_seed):
    eqs, unknowns, param = workload(s,c)
    expected = evaluate(s,c)
    if not isinstance(observed,list) or len(observed) != len(expected):
        return False
    names = {v.name:v for v in (*unknowns,param)}

    def unpack(row):
        if type(row) is not dict or set(row) != {"values","multiplicity"}:
            raise ValueError("Malformed solution row")
        vals = row["values"]
        mult = row["multiplicity"]
        if type(vals) is not list or len(vals)!=len(unknowns) or type(mult) is not int or mult<1:
            raise ValueError("Wrong solution dimension or multiplicity")
        return tuple(decode(tree,s,names) for tree in vals),mult

    targets = [unpack(row) for row in expected]
    rng = Random(points_seed+c["case"])
    points = [{v:rng.randint(19,997) for v in names.values()} for _ in range(4)]
    for row in observed:
        values,mult = unpack(row)
        approximate = any(v.has(s.Float) for v in values)
        sub = dict(zip(unknowns,values))
        for eq in eqs:
            residual = eq.subs(sub,simultaneous=True)
            if not approximate and s.simplify(residual) != 0:
                return False
            # Evaluate the substituted equation without SymPy folding its constants
            # first, so that the numerical witness also exercises MPFR arithmetic.
            for point in points:
                bindings = dict(point)
                bindings.update({var:postfix(value,point) for var,value in sub.items()})
                if not close(postfix(eq,bindings),"0"):
                    return False
        for idx,(tgt,weight) in enumerate(targets):
            if mult!=weight:
                continue
            if not approximate and any(s.simplify(v-t)!=0 for v,t in zip(values,tgt)):
                continue
            if all(close(postfix(v,p),postfix(t,p)) for v,t in zip(values,tgt) for p in points):
                targets.pop(idx)
                break
        else:
            return False
    return not targets


def comparison(candidate,checker,seed):
    batches = {}
    for mutated in (False,True):
        ok,errors = 0,0
        batch = list(cases(seed,mutated))
        for c in batch:
            try:
                ok += int(checker(c,candidate(c)))
            except (ValueError,ArithmeticError,TypeError,TimeoutError,ChildProcessError,AttributeError):
                errors += 1
        batches["mutated" if mutated else "original"] = {"cases":len(batch),"passed":ok,"errors":errors}
    return {"seed":seed,"batches":batches,"solver_pass":batches["original"]["passed"]/50}


if __name__ == "__main__":
    import sympy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mpfr_probe")
    args = parser.parse_args()
    close = load_probe(args.mpfr_probe)
    print(json.dumps(comparison(lambda c:evaluate(sympy,c),
                                lambda c,rows:verify(sympy,c,rows,close,1731),482103),sort_keys=True))
