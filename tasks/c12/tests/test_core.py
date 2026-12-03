from fractions import Fraction
import math
import unittest

import sympy as s

from tasks.c12.host.core import cases, evaluate


class CoreTests(unittest.TestCase):
    def test_exact_arithmetic_and_representation(self):
        base = list(cases(72))
        changed = list(cases(72, True))
        self.assertEqual(len(base), 120)
        self.assertEqual(len({c["op"] for c in base}), 12)
        for a,b in zip(base,changed):
            self.assertNotEqual(a["names"], b["names"])
            self.assertNotEqual(a["coefficients"], b["coefficients"])
        for c in base:
            n,m = c["coefficients"]
            op = c["op"]
            i = c["variant"]
            with self.subTest(op=op, variant=i):
                if op == "large_integer":
                    a = 10**(65+7*i)+n
                    self.assertEqual(evaluate(s,c), [str(3*a*a*m+3*a*m*m+m**3), "1"])
                elif op == "rational":
                    den = 2**(40+i)*3**n
                    a,b = Fraction(-n,den), Fraction(n+1,den+m)
                    r = (a+b)/(a-b)
                    self.assertEqual(evaluate(s,c), list(map(str,(r.numerator,r.denominator))))
                elif op == "precision":
                    self.assertEqual(evaluate(s,c), [True, n])
                elif op == "intern":
                    self.assertEqual(evaluate(s,c), [True]*4)
                elif op == "commuting_order":
                    self.assertEqual(evaluate(s,c), [False,True,True])
                elif op == "expand":
                    degree = i%4+3
                    expected = [[[str(math.comb(degree,j)*math.comb(degree-j,k)
                                      * n**(degree-j-k)), "1"]
                                 for k in range(degree-j+1)] for j in range(degree+1)]
                    self.assertEqual(evaluate(s,c), expected)
