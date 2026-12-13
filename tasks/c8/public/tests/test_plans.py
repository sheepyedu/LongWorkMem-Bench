import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from interventions import arrival,constant,excite,response,set_interval
from telemetry import Slice


class CommissioningPlans(unittest.TestCase):
    def test_half_open_setpoint_interval(self):
        base=constant("night",5,pump=0.52)
        trial=set_interval(base,1,3,pump=0.57)
        self.assertEqual([r["pump"] for r in trial["controls"]],[0.52,0.57,0.57,0.52,0.52])
        self.assertEqual(base["controls"][1]["pump"],0.52)

    def test_only_published_excitation_channels(self):
        base=constant("sun",8)
        self.assertEqual(excite(base,"load","multisine",0.06)["steps"],8)
        for args in (("load","multisine",0.2),("temperature","step",float("nan")),
                     ("internal","step",0.1)):
            with self.assertRaises(ValueError):
                excite(base,*args)
        self.assertNotIn("excitation_override",base)

    def test_arrival_requires_sustained_excursion(self):
        rows=[{"tick":7,"T":0.9},{"tick":8,"T":None},{"tick":9,"T":1.3},{"tick":10,"T":1.1}]
        self.assertEqual(arrival(rows,"T",0.8),9)
        self.assertIsNone(arrival(rows,"T",1.5))

    def test_matched_pair_alignment(self):
        a=Slice(("p",),[{"tick":0,"p":5.1},{"tick":2,"p":5.0}],[])
        b=Slice(("p",),[{"tick":1,"p":None},{"tick":2,"p":5.3}],[])
        diff=response(a,b,["p"])
        self.assertEqual(len(diff),1)
        self.assertAlmostEqual(diff[0]["p"],0.3)


if __name__=="__main__":
    unittest.main()
