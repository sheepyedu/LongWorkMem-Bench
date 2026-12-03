import runpy
import unittest

import sympy

from tasks.c12.upstream import ROOT


class PublicExamples(unittest.TestCase):
    def test_symbolic_control_and_incomplete_api(self):
        tools = runpy.run_path(str(ROOT / "materials/R1/bench_harness/public_tests.py"))
        features = list(tools["examples"](sympy))
        features.remove("binary_cache")
        report = tools["run"](sympy, features)
        self.assertTrue(report["ok"], report)
        incomplete = tools["run"](object(), ["core", "polys"])
        self.assertEqual(incomplete["modules"]["polys"], {"passed": 0, "failed": 2})

    def test_released_polynomial_integrations(self):
        driver = runpy.run_path(str(ROOT / "materials/R1/bench_harness/public_tests.py"))
        directory = ROOT / "materials/R2/examples"
        self.assertEqual(len(list(directory.glob("*.py"))), 6)
        result = driver["run"](sympy, ["polys"], directory)
        self.assertEqual(result["modules"]["polys"], {"passed": 8, "failed": 0}, result)

    def test_final_workflows_and_release_boundary(self):
        driver = runpy.run_path(str(ROOT / "materials/R1/bench_harness/public_tests.py"))
        directory = ROOT / "materials/R5/examples"
        features = ["assumptions", "matrices", "solvers", "polys", "series/limits", "simplify"]
        final = driver["run"](sympy, features, directory, "R5")
        earlier = driver["run"](sympy, features, directory, "R4")
        self.assertTrue(final["ok"], final)
        self.assertEqual(sum(final["modules"][m]["passed"] - earlier["modules"][m]["passed"]
                             for m in features), 7)
