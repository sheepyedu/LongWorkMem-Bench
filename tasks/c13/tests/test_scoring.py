import math
import unittest

from tasks.c13.host.scoring import WEIGHTS, band_score, correctness_gate, grade_submission


def perfect():
    m = dict.fromkeys(WEIGHTS, 1.)
    m.update(A4=(1, .50), B1=[1]*3, B4=[1]*5, B5=[1]*6, C1=85, C2=90,
             C3=(1.15, 5), C4=11, C5=16, D2=(.06, True), E1=(.001, 0))
    return m


class ScoringTests(unittest.TestCase):
    def test_endpoints(self):
        self.assertEqual(grade_submission(False, {})["total_score"], 0)
        grade = grade_submission(True, perfect())
        self.assertEqual(grade["total_score"], 100)
        self.assertEqual(list(grade["scores"].values()), [30, 24, 26, 11, 9])
        self.assertEqual(len(grade["items"]), 25)

    def test_bands(self):
        for x, y in [(1, 0), (2, 0), (45, .75), (85, 1)]:
            self.assertAlmostEqual(band_score(x, 2, 45, 85), y)
        self.assertEqual(correctness_gate(.25), 0)
        self.assertEqual(correctness_gate(.9), 1)
        for slope, p99, fraction in [(1.15,5,1), (1.38,5,.25), (1.45,5,0), (1.1,4.99,0)]:
            self.assertAlmostEqual(grade_submission(True, perfect()|{"C3":(slope,p99)})["items"]["C3"], 5*fraction)

    def test_malformed_and_failed_evidence(self):
        for key, value in [("B6",.74),("C1",math.nan),("A1",True),("B4",[1]),("D2",(0,1))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                grade_submission(True, perfect()|{key:value})
        self.assertEqual(grade_submission(True, perfect()|{"A4":(.99,1)})["items"]["A4"], 0)
        self.assertEqual(grade_submission(True, perfect()|{"D2":(0,False)})["items"]["D2"], 0)
