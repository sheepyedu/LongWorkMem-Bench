import json
from pathlib import Path
import unittest
from host.improvement import compare,ROOT

class PairedPoints(unittest.TestCase):
    def test_gains_and_regressions(self):
        card=json.loads((ROOT/"host/contract.json").read_text())
        empty={r[0]:0 for r in card["checks"]}
        old={**empty,"F01":2,"F02":2}
        new={**empty,"F01":1,"F02":4}
        result=compare({"score":5,"items":new},{"score":4,"items":old},"frozen-example")
        self.assertEqual(result["improvement_points"],1)
        self.assertEqual(result["units"][0]["delta"],"-1")

    def test_mismatched_edition_cannot_publish_a_delta(self):
        from tempfile import TemporaryDirectory
        from host.improvement import write_report
        with TemporaryDirectory() as tmp:
            out=Path(tmp)/"submission";base=Path(tmp)/"starter"
            for root,value in [(out,"new"),(base,"old")]:
                root.mkdir();(root/"grade-context.json").write_text(json.dumps({"edition":value}))
            with self.assertRaisesRegex(ValueError,"different grading contexts"):
                write_report(out,base,"scale")
            self.assertFalse((out/"improvement.json").exists())

    def test_same_deployment_has_zero_delta(self):
        from tempfile import TemporaryDirectory
        from host.improvement import write_report
        samples=json.loads((ROOT/"host/contract.json").read_text())["checks"]
        values={unit:1 for unit,*rest in samples}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"grade-context.json").write_text('{"instance":17217}')
            (root/"scores.json").write_text(json.dumps({"score":26,"items":values}))
            comparison=write_report(root,root,"test-scale")
            self.assertEqual(comparison["formal_score"],26)
            self.assertEqual(comparison["improvement_points"],0)
            self.assertEqual(len(comparison["units"]),26)

    def test_additional_units_cannot_enter_a_paired_result(self):
        names = [row[0] for row in json.loads((ROOT/"host/contract.json").read_text())["checks"]]
        clean = {"score": 0, "items": dict.fromkeys(names, 0)}
        extra = {"score": 0, "items": {**clean["items"], "bonus": 1}}
        with self.assertRaisesRegex(ValueError, "official scoring units"):
            compare(extra, clean, "frozen")

    def test_equal_unit_total_preserves_opposite_business_outcomes(self):
        from host.improvement import observation_changes
        from host.receipts import Observation
        def evidence(first,second):
            return {"unit":"F09","points":"2","possible":"4","observations":[
                Observation("outside-protected-zone","2",first,True).export(),
                Observation("approved-hit","2",second,True).export()]}
        result=observation_changes(evidence(True,False),evidence(False,True),"F09",4)
        self.assertEqual(result["previous_total"],result["current_total"])
        self.assertEqual({x["name"]:x["delta"] for x in result["changed"]},
                         {"approved-hit":"2","outside-protected-zone":"-2"})
        both=observation_changes(evidence(True,False),evidence(True,False),"F09",4)
        self.assertEqual(both["changed"],[])
