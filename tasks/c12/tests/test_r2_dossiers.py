import json
from pathlib import Path
import unittest

import sympy

from tasks.c12.upstream import ROOT


class CustomerRecords(unittest.TestCase):
    def test_r2_examples(self):
        directory = ROOT / "materials/R2"
        records = {p.stem for p in (directory / "dossiers").glob("*.md")}
        self.assertEqual(len(records), 12)
        self.assertEqual(len(list((directory / "examples").glob("*.py"))), 6)
        cases = json.loads(Path(__file__).with_name("r2_customer_cases.json").read_text())
        self.assertEqual(set(cases), records - {"Project-Helios"})
        for name, case in cases.items():
            with self.subTest(record=name):
                self.assertNotIn("```", (directory / "dossiers" / (name + ".md")).read_text())
                exec(compile(case, name, "exec"), {"s": sympy})
