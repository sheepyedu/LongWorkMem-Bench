from fractions import Fraction
import unittest

import sympy as s

from tasks.c12.host import calculus, matrices


def frac(pair):
    return Fraction(int(pair[0]),int(pair[1]))


class CalculusMatrixTests(unittest.TestCase):
    def test_limits_and_laurent_coefficients(self):
        for c in list(calculus.cases(11))[:10]:
            op = c["op"]
            n,m = c["coefficients"]
            value = calculus.evaluate(s,c)
            if op.startswith("series"):
                order, complete, coeffs = value
                self.assertEqual(order, 3)
                self.assertTrue(complete)
                leading = {
                    "series_log": [0,0,n], "series_sqrt": [0,0,Fraction(n,2)],
                    "series_pole": [1,n-m,Fraction(n**2,2)-n*m+m**2],
                    "series_trig": [0,n,-n*m], "series_composed": [0,0,1],
                }
                self.assertEqual([frac(v) for v in coeffs[:3]], leading[op])
            elif op == "limit_pole":
                self.assertEqual(value, "positive_infinity" if c["swap"] else "negative_infinity")
            else:
                expected = {"limit_nested": n, "limit_scale": -Fraction(n*n,2),
                            "limit_log": n-m, "limit_side": m+(1 if c["swap"] else -1)}
                self.assertEqual(frac(value), expected[op])

    def test_symbolic_matrix_invariants(self):
        batch = list(matrices.cases(42))
        self.assertEqual(len(batch), 45)
        self.assertEqual(len(list(calculus.cases(42))), 60)
        for case in batch[:9]:
            with self.subTest(case["op"]):
                out = matrices.evaluate(s,case)
                n,m = case["coefficients"]
                if case["op"] == "bareiss":
                    z = 41
                    expected = z*((z+1)*(z-1)-n*m)-n*(m*(z-1)-n)+m*m-z-1
                    self.assertEqual(frac(out[0]),expected)
                if case["op"] == "singular":
                    self.assertEqual(frac(out),0)
                if case["op"] == "lu":
                    self.assertEqual(out,[True]*4)
                if case["op"] == "rref":
                    self.assertEqual(out[0],[1,2])
                if case["op"] == "nullspace":
                    self.assertEqual(out,[2,2,True])
                if case["op"] == "ill_conditioned":
                    inverse = list(map(frac,out[1]["values"][0]))
                    product = [[sum(Fraction(m,n+i+k)*inverse[4*k+j] for k in range(4))
                                for j in range(4)] for i in range(4)]
                    self.assertEqual(product, [[int(i==j) for j in range(4)] for i in range(4)])
