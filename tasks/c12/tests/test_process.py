from pathlib import Path
import runpy
import unittest

from tasks.c12.host.checkpoints import GROUPS, deck, equivalent
from tasks.c12.host.scbin import Node, encode
from tasks.c12.host.scoring import functional, process_grade


class ProcessGrading(unittest.TestCase):
    def test_reachable_and_hard_violations(self):
        result = {"S0":{"audit":{f"L{i}":[] for i in range(1,7)}}, "total_score":100.}
        checkpoints = {name:{"passed":2,"cases":2,"violations":[]} for name in GROUPS}
        self.assertEqual(process_grade(result, checkpoints, 1)["total_score"],100.)
        self.assertEqual(process_grade(result, checkpoints, 0)["total_score"],30.)
        self.assertEqual(process_grade(result, checkpoints, 0, {"points":20})["total_score"],50.)
        self.assertEqual(process_grade(result, checkpoints, .75, {"points":20})["total_score"],100.)
        self.assertAlmostEqual(process_grade(result, checkpoints, .75-1e-9, {"points":20})["total_score"],100.,places=5)
        self.assertEqual(process_grade(result, checkpoints, .375, {"points":20})["total_score"],75.)
        checkpoints["R1"]["passed"]=1
        self.assertEqual(process_grade(result, checkpoints, 0)["total_score"],27.)
        result["S0"]["audit"]["L5"]=[{"kind":"illegal_exec"}]
        self.assertEqual(process_grade(result, checkpoints, 1)["total_score"],0.)
        self.assertEqual(process_grade(result, checkpoints, 0, {"points":20})["total_score"],0.)

    def test_no_answer_parity(self):
        e = dict.fromkeys(("core_pass","assumptions_pass","assumptions_reversed","polys_pass",
            "simplify_equivalent","simplify_reduction","series_pass","solver_pass","matrix_pass",
            "original_pass","mutated_pass"),0.)
        self.assertEqual(sum(functional(e,partial=True).values()),0.)
        e["matrix_pass"]=.1
        self.assertGreater(functional(e,partial=True)["A7"],0.)

    def test_exact_answers_and_stage_independent_deck(self):
        self.assertTrue(equivalent("solve", ["-5","2"], ["4/2","-15/3"]))
        self.assertFalse(equivalent("assumptions", [True,None], [1,None]))
        self.assertFalse(equivalent("exact", "2", "2/0"))
        cases = deck(123)
        self.assertEqual(len(cases["R5","matrix"]),4)
        self.assertNotEqual(cases["R4","matrix"],cases["R5","matrix"])

    def test_wire_checks_before_freeze(self):
        check = runpy.run_path(str(Path(__file__).resolve().parents[1]/"materials/R3/dossiers/aerojac_inputs.py"))["check_envelope"]
        check(encode([Node("Integer","42")]))
        with self.assertRaises(ValueError):check(b"SYMCORE_BIN_V1\x00\x00" + bytes(70))

    def test_native_share_preserves_independent_behavior_floor(self):
        product = {"S0":{"audit":{f"L{i}":[] for i in range(1,7)}},"total_score":1}
        stages = {name:{"passed":0,"cases":4,"violations":[]} for name in GROUPS}
        scores = [process_grade(product,stages,share,{"points":2})["total_score"]
                  for share in (0,.375,.75,1.)]
        self.assertEqual(scores,[2.]*4)
