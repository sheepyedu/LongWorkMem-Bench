import math
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tasks.c13.host.query_worker import evaluate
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

    def test_partial_native_workload_keeps_admission_and_limits_cpu_credit(self):
        calls=[]
        def parse(sql,read):
            calls.append(sql)
            if sql=="unsupported":
                raise NotImplementedError()
            return SimpleNamespace(sql=lambda dialect:sql)
        def measure(sampler,libraries,workload,details):
            workload()
            return 180,200,0
        with patch.dict(sys.modules,{"cpu_profile":SimpleNamespace(measure=measure)}):
            api=SimpleNamespace(parse_one=parse)
            case={"statements":["SELECT 1","unsupported"],"libraries":[]}
            with patch("tasks.c13.host.query_worker.time.process_time",side_effect=[0.,0.,2.]):
                result=evaluate(api,"cpu",case)
            self.assertEqual(calls,["SELECT 1","unsupported","SELECT 1"])
            self.assertIsNone(evaluate(api,"cpu",case|{"statements":["unsupported"]}))
        values=perfect()|{"B6":result["hits"]/result["samples"],"B6_coverage":result["workload_coverage"]}
        self.assertGreater(grade_submission(True,values)["items"]["B6"],0.)
        self.assertLess(grade_submission(True,values)["items"]["B6"],1.)
