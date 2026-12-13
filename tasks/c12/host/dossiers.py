"""Host comparison for the six cross-module customer obligations."""
import json
from random import Random

from .dossier_worker import evaluate

CASES = {"nameplate":[True]*4,"gatehouse":[True,None,False,True],"echo":[True]*5,
         "glass":[True]*4,"residual":[True]*2,"lost_root":[True]*3}


def comparison(candidate,seed):
    rng = Random(seed)
    results = []
    for name,expected in CASES.items():
        passed = True
        for _ in range(3):
            c = {"case":name,"coefficients":rng.sample(range(2,12),2),
                 "names":[f"pi_{rng.getrandbits(32):08x}",f"nu_{rng.getrandbits(32):08x}"]}
            try:
                observed = candidate(c)
                valid = (isinstance(observed,list) and len(observed)==len(expected)
                         and all(v is w for v,w in zip(observed,expected)))
            except (ValueError,TypeError,ArithmeticError,AttributeError,ChildProcessError):
                valid = False
            passed &= valid
        results.append(passed)
    return {"dossiers":results}


if __name__ == "__main__":
    import sympy
    print(json.dumps(comparison(lambda c:evaluate(sympy,c),482103)))
