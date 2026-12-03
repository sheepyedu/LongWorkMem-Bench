"""Host-only equality and complexity measurement for expression simplification."""
import json
import re

from .functional_cases import generate
from .simplify_check import check as bounded_check
from .simplify_worker import evaluate, workload

OPERATIONS = ("rational_identity","telescoping","ratsimp","trigsimp","powsimp",
              "radsimp","collect","apart","together","trig_rational")


def cases(seed, mutated=False):
    return generate(seed, OPERATIONS, 7, mutated)


def decode(tree,s,symbols):
    remaining = 512

    def integer(text):
        if not isinstance(text,str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,29})",text):
            raise ValueError("Malformed integer")
        return int(text)

    def visit(node,depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 30 or not isinstance(node,list) or not node:
            raise ValueError("Malformed or oversized expression")
        head,*args = node
        if head == "float" and len(args)==1:
            text = args[0]
            if type(text) is not str or not re.fullmatch(r"-?[0-9]{1,60}(?:\.[0-9]{1,70})?(?:[eE][+-]?[0-9]{1,3})?", text):
                raise ValueError("Malformed decimal")
            return s.Float(text, 60)
        if head == "integer" and len(args)==1:
            return s.Integer(integer(args[0]))
        if head == "rational" and len(args)==2:
            n,d = map(integer,args)
            if d <= 0:
                raise ValueError("Expected positive denominator")
            return s.Rational(n,d)
        if head == "symbol" and len(args)==1:
            if type(args[0]) is not str or args[0] not in symbols:
                raise ValueError("Unexpected symbol")
            return symbols[args[0]]
        arities = {"Add": (2,64), "Mul": (2,64), "Pow": (2,2), "sin": (1,1),
                   "cos": (1,1), "tan": (1,1), "exp": (1,1), "log": (1,1)}
        if type(head) is not str or head not in arities:
            raise ValueError("Unexpected constructor")
        lo,hi = arities[head]
        if not lo<=len(args)<=hi:
            raise ValueError("Wrong constructor arity")
        parts = [visit(arg,depth+1) for arg in args]
        return getattr(s,head)(*parts,evaluate=False)

    return visit(tree,0)


def measure(s,case,tree):
    expr,x,y = workload(s,case)
    out = decode(tree,s,{x.name:x,y.name:y})
    before = int(s.count_ops(expr))
    after = int(s.count_ops(out))
    equivalent = s.simplify(expr-out) == 0
    return bool(equivalent), (before-after)/max(1,before) if equivalent else 0.0


def comparison(evaluate_candidate, seed, check=bounded_check):
    """The check callback runs the reference mathematics in a bounded process."""
    batches = {}
    for mutated in (False,True):
        passed, reduction, errors = 0,0.0,0
        batch = list(cases(seed,mutated))
        for c in batch:
            try:
                same, decline = check(c,evaluate_candidate(c))
            except (ArithmeticError, ValueError, TypeError, AttributeError, TimeoutError, ChildProcessError):
                errors += 1
            else:
                passed += int(same)
                reduction += decline
        batches["mutated" if mutated else "original"] = {
            "cases": len(batch), "equivalent": passed, "errors": errors,
            "mean_reduction": reduction/len(batch)}
    base = batches["original"]
    return {"seed": seed, "batches": batches, "simplify_equivalent": base["equivalent"]/base["cases"],
            "simplify_reduction": base["mean_reduction"]}


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(lambda c:evaluate(sympy,c),482103,
                                lambda c,t:measure(sympy,c,t)),sort_keys=True))
