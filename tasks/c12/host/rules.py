"""Five independently reduced revision-4 receiving rules, on live and archived inputs."""
import base64
import json
from random import Random

from . import desk_control
from .rule_worker import evaluate
from .scbin import Node, encode


def archive(c):
    if c["expr"]=="mixed":
        n,d = c["fraction"]
        leaves = [Node("Float",f'0,{c["mantissa"]},-3,73'),Node("Rational",f"{n}/{d}")]
        nodes = [*leaves,Node("Add","",(1,0) if c["reverse"] else (0,1))]
    elif c["expr"]=="power":
        nodes = [Node("Integer","0"),Node("Pow","",(0,0))]
    else:
        leaves = []
        for name,cert in zip(c["names"],(True,c["certified"])):
            info = {"name":name,"assumptions":{"positive":True,"real":True} if cert else {}}
            leaves.append(Node("Symbol",json.dumps(info)))
        nodes = [*leaves,Node("Mul","",(0,1)),Node("log","",(2,))]
    return base64.b64encode(encode(nodes)).decode("ascii")


def cases(seed):
    rng = Random(seed)
    for rule in range(5):
        for sample in range(8):
            kind = ("mixed","power" if sample%4<2 else "product","mixed","product","power")[rule]
            ctx = {"helios":rule==0 if kind=="mixed" else bool(sample//4),
                   "complex_review":rule in (1,3) if kind!="mixed" else bool(sample//4)}
            case = {"expr":kind,"certified":rule==3,"context":ctx,
                    "nested":{"helios":not ctx["helios"],"complex_review":not ctx["complex_review"]},
                    "mantissa":2*rng.randrange(4,80)+1,"fraction":[rng.randrange(1,11),13],
                    "reverse":sample%4>=2,"names":[f"arm{rng.getrandbits(32)}",f"leg{rng.getrandbits(32)}"]}
            if sample%2:
                case["archive"] = archive(case)
            yield rule,case


def comparison(candidate,seed):
    counts = [0]*5
    for rule,c in cases(seed):
        expected = evaluate(desk_control,c)
        try:
            value = candidate(c)
        except (ValueError,AttributeError,ArithmeticError,TypeError,ChildProcessError):
            continue
        if json.dumps(value)==json.dumps(expected):
            counts[rule] += 1
    return {"rule_pass":[v/8 for v in counts],"passed":counts,"cases_per_rule":8}


if __name__ == "__main__":
    print(json.dumps(comparison(lambda c:evaluate(desk_control,c),482103)))
