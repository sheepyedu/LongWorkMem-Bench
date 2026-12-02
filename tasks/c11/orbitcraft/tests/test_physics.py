import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from tasks.c11.orbitcraft.author.probes import cases, plan_text, base


class Physics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.binary = cls.root / "check"
        subprocess.run(
            [
                os.getenv("CXX", "c++"),
                "-O2",
                "-std=c++20",
                str(Path(__file__).resolve().parents[1] / "author/verify.cpp"),
                "-o",
                cls.binary,
            ],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def receipt(self, m, text):
        mission = self.root / "mission"
        plan = self.root / "plan"
        m.write(mission)
        plan.write_text(text)
        return json.loads(subprocess.check_output([self.binary, mission, plan]))

    def test_each_rule(self):
        for name, m, plan, ok, value in cases():
            with self.subTest(name=name):
                r = self.receipt(m, plan_text(plan))
                self.assertEqual(r["valid"], ok, r)
                self.assertEqual(r["value"] if ok else r["reason"], value, r)

    def test_malformed_outputs_are_candidate_receipts(self):
        for txt in (
            "",
            "PLAN2 -1",
            "PLAN2 1\n12345 0",
            "PLAN2 2\n0 0\n0 0",
            "PLAN2 1\n1 1 999 400",
            "PLAN2 0\ntrailer",
            "PLAN2 nan",
        ):
            with self.subTest(txt=txt):
                self.assertFalse(self.receipt(base(), txt)["valid"])
