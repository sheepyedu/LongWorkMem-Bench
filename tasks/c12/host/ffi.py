"""Twenty customer and exception controls for bidirectional plugin calls."""
import json
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from .plugin_worker import observe
from ..plugins import PROFILES,stage_plugins


def cases(seed):
    rng = Random(seed)
    for name in (*PROFILES,"exception-reentry","borrowed-view"):
        arity = len(PROFILES[name])-1 if name in PROFILES else 1
        yield {"name":name,"arity":arity,"names":[f"p_{rng.getrandbits(32):08x}" for _ in range(arity)],
               "points":[rng.sample(range(2,14),arity) for _ in range(3)]}


def passes(s,c,result):
    if c["name"] not in PROFILES:
        want = 4 if c["name"]=="exception-reentry" else 2
        return isinstance(result,list) and len(result)==want and all(v is True for v in result)
    x,a,b = s.symbols("x a b",positive=True)
    variables = (x,a,b)[:c["arity"]]
    formula = s.sympify(PROFILES[c["name"]][0],locals={"x":x,"a":a,"b":b})
    items = [formula,*(formula.diff(v) for v in variables)]
    if type(result) is not list or len(result)!=len(c["points"]):
        return False
    with localcontext() as ctx:
        ctx.prec = 60
        for row,point in zip(result,c["points"]):
            if type(row) is not list or len(row)!=len(items):
                return False
            for text,item in zip(row,items):
                if type(text) is not str or len(text)>160:
                    return False
                expected = Decimal(str(item.subs(dict(zip(variables,point))).evalf(52)))
                value = Decimal(text)
                if not value.is_finite() or abs(value-expected)>Decimal("1e-35"):
                    return False
    return True


def comparison(candidate,seed):
    import sympy
    outcomes = {}
    for c in cases(seed):
        try:
            outcomes[c["name"]] = passes(sympy,c,candidate(c))
        except (ArithmeticError,InvalidOperation,ValueError,TypeError,AttributeError,ChildProcessError):
            outcomes[c["name"]] = False
    return {"ffi_passed":sum(outcomes.values()),"cases":outcomes}


if __name__ == "__main__":
    import sympy
    with TemporaryDirectory() as tmp:
        plugins = Path(tmp)/"plugins"
        stage_plugins(plugins)
        print(json.dumps(comparison(lambda c:observe(sympy,c,plugins),482103),sort_keys=True))
