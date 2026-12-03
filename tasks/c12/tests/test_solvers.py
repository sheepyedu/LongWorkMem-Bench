import copy
from pathlib import Path
import os
import unittest

import sympy as s

from tasks.c12.host.solvers import cases, evaluate, load_probe, verify
from tasks.c12.host.simplify_check import check_solutions


class SolverTests(unittest.TestCase):
    def test_rejects_partial_duplicate_and_wrong_multiplicities(self):
        case = next(c for c in cases(1) if c["op"]=="multiroots")
        rows = evaluate(s,case)
        close = lambda a,b: True
        for bad in (rows[:1], [rows[0]]*2, [], None):
            self.assertFalse(verify(s,case,bad,close,31))
        bad = copy.deepcopy(rows)
        bad[0]["multiplicity"] += 1
        self.assertFalse(verify(s,case,bad,close,31))
        self.assertTrue(verify(s,case,rows[::-1],close,31))

    def test_substitution_rejects_wrong_roots(self):
        case = next(c for c in cases(1) if c["op"]=="rational_eq")
        n,_ = case["coefficients"]
        bad = [{"values":[["integer",str(n)]],"multiplicity":1}]
        self.assertFalse(verify(s,case,bad,lambda a,b: True,19))

    @unittest.skipUnless(os.getenv("C12_MPFR_PROBE"),"host MPFR probe is not configured")
    def test_mpfr_tolerance_and_external_checker(self):
        lib = Path(os.environ["C12_MPFR_PROBE"])
        close = load_probe(lib)
        self.assertTrue(close("1 1e-45 +","1"))
        self.assertFalse(close("1 1e-29 +","1"))
        self.assertFalse(close("1 0 /","0"))
        self.assertFalse(close("unregistered","0"))
        case = next(c for c in cases(52) if c["op"]=="exponential")
        rows = evaluate(s,case)
        self.assertTrue(check_solutions(case,rows,lib,4829))
        self.assertFalse(check_solutions(case,[],lib,4829))
