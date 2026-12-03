"""Private differential observations and machine-relative per-operation deadlines."""
from fractions import Fraction
from statistics import median
import time

from . import extremes,fuzz
from .fuzz_worker import symbolic


def deadlines(seed):
    import sympy
    reference = {op:[] for op in fuzz.OPERATIONS}
    for case in fuzz.cases(seed,36):
        start = time.perf_counter()
        got = symbolic(sympy,case)
        elapsed = time.perf_counter()-start
        if got!=fuzz.expected(case):
            raise ValueError("Pinned reference failed differential control")
        reference[case["operation"]].append(elapsed)
    return {op:max(.2,8*median(values)) for op,values in reference.items()}


def run(query,seed):
    timeouts = deadlines(seed)
    def evaluate(case):
        raw = query("fuzz",case,timeouts[case["operation"]])
        if type(raw) is not str:
            return None
        try:
            return Fraction(raw)
        except (ValueError,ZeroDivisionError):
            return None
    campaign = fuzz.campaign(seed,evaluate)
    edges = extremes.comparison(lambda i:query("edge",i))
    return {"campaign":campaign,"edges":edges,"timeout_seconds":timeouts}
