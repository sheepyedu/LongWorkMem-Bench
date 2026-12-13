import json
import unittest

import sympy as s

from tasks.c12.host.poly_worker import evaluate, factors, numerator_denominator
from tasks.c12.host.polynomials import cases


class PolyTests(unittest.TestCase):
    def test_size_support_and_protocol(self):
        base, changed = list(cases(11)), list(cases(11, True))
        self.assertEqual(len(base), 80)
        self.assertEqual(len({q["op"] for q in base}), 10)
        for a, b in zip(base, changed):
            self.assertNotEqual(a["names"], b["names"])
            self.assertNotEqual(a["coefficients"], b["coefficients"])
            self.assertNotEqual(a["swap"], b["swap"])
        for case in base[:10]:
            with self.subTest(case["op"]):
                result = evaluate(s, case)
                self.assertLess(len(json.dumps(result)), 16384)

    def test_closed_form_witnesses(self):
        for case in list(cases(10))[:10]:
            x, y, z = map(s.Symbol, case["names"])
            n, m = case["coefficients"]
            p, q = x+n*y+m, x-m*y+n
            roots_product = ((m*y)**2+n*y*(m*y)+m-n)**2+n*(2*m*y+n*y)**2
            exprs = {
                "integer_gcd": 3*p*q, "rational_lcm": p**2*q**2,
                "expression_domain": 2*z*(z+1)*x**2*y+(z+1)**2*y**2,
                "factor": (p*q)**2*(x+y+n)**3, "sqf": (p*q)**2*(x+y+n)**3,
                "cancel": p/q, "quotient": p*q/n, "shared_resultant": s.Integer(0),
                "remainder": (y**2+n*y**2+m)*x+y, "resultant": roots_product}
            op = case["op"]
            points = case["points"] if op == "expression_domain" else (0,)
            expected = [numerator_denominator(s, exprs[op], (x,y), z, k) for k in points]
            with self.subTest(op):
                self.assertEqual(evaluate(s, case)["specializations"], expected)

    def test_factor_and_cancellation_reject_equivalent_noop(self):
        x,y,z = s.symbols("x y z")
        p,q = x+y+5, x-y+2
        expr = (p*q)**2
        self.assertNotEqual(factors(s, expr, (x,y)), factors(s, expr.expand(), (x,y)))
        unreduced = (p*p*q).expand() / (p*q*q).expand()
        self.assertNotEqual(numerator_denominator(s, unreduced, (x,y), z, 0),
                            numerator_denominator(s, p/q, (x,y), z, 0))
