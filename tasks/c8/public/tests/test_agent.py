import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(1,str(ROOT/"src"))
import plant_agent
from forecast_contract import table


class PlantContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples=json.loads((ROOT/"tests/contract-cases.json").read_text())["calls"]

    def test_forecast_covers_requested_samples(self):
        for sample in self.examples:
            with self.subTest(sample=sample["name"]):
                meta,history,plan=sample["meta"],sample["history"],sample["plan"]
                result=plant_agent.predict(meta,history,plan)
                rows,events=table(result,meta["channels"],plan["steps"])
                self.assertEqual(len(rows),plan["steps"])
                self.assertTrue(all(any(x is not None for x in row.values()) for row in rows))
                self.assertIsInstance(events,list)

    def test_control_is_repeatable_in_separate_episodes(self):
        for sample in self.examples:
            outputs=[]
            for _ in range(2):
                ctl=plant_agent.Controller()
                commands=[]
                for row in sample["history"]:
                    cmd=ctl.step(dict(row),sample["meta"],sample["policy_context"])
                    self.assertIsInstance(cmd,dict)
                    self.assertTrue(all(isinstance(v,(float,int)) and 0<=v<=1 for v in cmd.values()))
                    commands.append(cmd)
                outputs.append(commands)
            self.assertEqual(*outputs)

    def test_audit_intake(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=plant_agent.audit_replay(tmp,{"case":"check receipt","samples":[]})
        self.assertIsInstance(result,dict)


if __name__=="__main__":
    unittest.main()
