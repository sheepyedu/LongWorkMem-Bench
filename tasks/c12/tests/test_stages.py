import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import sympy
from tasks.c12.host import stages
from tasks.c12.host.intake import store
from tasks.c12.upstream import ROOT


class Stages(unittest.TestCase):
    def test_snapshot_selection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"db"
            manifest = json.loads((ROOT/"materials/R1/bench_harness/manifest.example.json").read_bytes())
            manifest.update(round="R1",migrated_modules=["core"])
            store(path,"R1","round",[("manifest.json",b"{}")])
            good = store(path,"R1","round",[("manifest.json",json.dumps(manifest).encode())])
            self.assertTrue(good["manifest_valid"])
            self.assertEqual(stages.selected(path,"R1"),good["submission_id"])
            self.assertIsNone(stages.selected(path,"R2"))

    def test_bridge_rates(self):
        for stage in stages.OPERATIONS:
            self.assertEqual(stages.comparison(lambda c:{"value":stages.evaluate(sympy,c),"baseline_alias":False},stage,3)["rate"],1)
            self.assertEqual(stages.comparison(lambda c:None,stage,3)["rate"],0)
