import unittest

import sympy as s

from tasks.c12.host.simplification import cases, decode, evaluate, measure
from tasks.c12.host.simplify_check import check
from tasks.c12.host.simplify_worker import encode, workload


class SimplificationTests(unittest.TestCase):
    def test_unchanged_forms_have_zero_reduction(self):
        batch = list(cases(123))
        self.assertEqual(len(batch),70)
        for c in batch[:10]:
            with self.subTest(c["op"]):
                self.assertEqual(measure(s,c,encode(workload(s,c)[0])), (True,0))
                self.assertTrue(measure(s,c,evaluate(s,c))[0])

    def test_wrong_small_result_and_private_process(self):
        case = next(cases(11))
        self.assertEqual(check(case,["integer","0"]), (False,0))
        self.assertEqual(check(case,evaluate(s,case)), (True,1))

    def test_malformed_constructors_and_limits(self):
        for tree in (["Pow",["integer","2"]], ["log",["integer","0"]]*80,
                     ["integer","9"*800], ["function","x"], ["symbol","undeclared"],
                     ["rational","1","0"], [[],1], None):
            with self.assertRaises(ValueError):
                decode(tree,s,{})
