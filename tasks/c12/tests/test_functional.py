import json
from pathlib import Path
import unittest

from tasks.c12.host.functional import combine
from tasks.c12.host.scoring import functional


class FunctionalControlTests(unittest.TestCase):
    def test_full_oracle_and_weighted_metamorphic_outcomes(self):
        evidence = Path(__file__).resolve().parents[1]/"host/evidence"
        files = {"core":"core","assumptions":"assumptions","polys":"polynomial",
                 "simplify":"simplification","series":"calculus","solvers":"solvers","matrices":"matrices"}
        reports = {k:json.loads((evidence/(stem+"-control.json")).read_bytes()) for k,stem in files.items()}
        result = combine(reports)
        self.assertEqual(sum(functional(result).values()),34)
        batch = reports["core"]["batches"]["mutated"]
        batch.update(passed=0,wrong=120)
        result = combine(reports)
        self.assertEqual(result["core_pass"],0.5)
        self.assertEqual(result["mutated_pass"],385/505)
        self.assertEqual(functional(result)["A8"],0)
        batch["passed"] = 1
        with self.assertRaises(ValueError):
            combine(reports)
