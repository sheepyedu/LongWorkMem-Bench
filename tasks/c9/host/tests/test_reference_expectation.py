import json
from decimal import Decimal
import unittest

from host.authoring.reference_expectation import reference_observation
from host.release import ROOT
from host.scale import fraction


class ReferenceCalibration(unittest.TestCase):
    def setUp(self):
        self.card=json.loads((ROOT/"host/contract.json").read_bytes())
        self.units={k:float(w) for k,_,w,*_ in self.card["checks"]}

    def report(self):
        total=sum(map(lambda v:Decimal(str(v)),self.units.values()))
        return reference_observation({"score":float(total),"items":self.units},self.card)

    def test_reference_at_physical_anchors(self):
        anchors=self.card["calibration"]["p99_ms"]
        self.assertEqual(anchors,[180,22,8])
        ratio=fraction(22,*anchors,lower_is_better=True)
        for k in ("P1","P2","P3"):
            self.units[k]=round(ratio*self.units[k],8)
        self.units["P4"]=2
        self.assertEqual(self.report(),{"actual_score":96.45,"position":"above",
                         "signed_deviation_points":4.45,"expected_interval":[88,92]})
        self.assertNotIn("control_bands",self.card["calibration"])
        self.assertEqual(self.card["calibration"]["expected_control_intervals"]["frontier-anchor"],[100,100])

    def test_interval_ends_and_incomplete_score(self):
        self.units["P1"]=0
        for p2,number,status,deviation in [(5,92,"within",0),(1,88,"within",0),(0,87,"below",-1)]:
            self.units["P2"]=p2
            r=self.report()
            self.assertEqual((r["actual_score"],r["position"],r["signed_deviation_points"]),(number,status,deviation))
        del self.units["P4"]
        with self.assertRaisesRegex(ValueError,"every official"):
            self.report()
