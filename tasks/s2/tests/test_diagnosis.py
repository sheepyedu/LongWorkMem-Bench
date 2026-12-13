"""Positive process exposures and matched negatives, independent of reference routing."""

from unittest import TestCase

from tasks.s2.physics import outcome
from tasks.s2.scenario import CASES, Instance, PRODUCTS, SEEDS


class DiagnosticConditions(TestCase):
    def test_first_two_causes_are_reachable_only_in_their_process_context(self):
        for seed in SEEDS:
            for variant in ("A", "flip"):
                b = Instance(seed=seed, variant=variant).bindings
                for case, step, machine, material in (
                    (1, "ETCH", "etch", "resist"), (2, "CLEAN", "water", "chem")
                ):
                    start, end = CASES[case]
                    recipe = {"resist": "PR-Alpha", "chem": "C-510", material: b[material]}
                    visit = {"stage": step, "tool": b[machine], "q_excess": 0}

                    def observe(sprint, routing=visit, settings=recipe):
                        return outcome(sprint, b, settings, [routing], PRODUCTS["P2"][0])

                    with self.subTest(seed=seed, variant=variant, case=case):
                        good, _, clear = observe(start, {**visit, "tool": None})
                        self.assertNotIn(case, clear)
                        for sprint in (start, end):
                            actual, _, causes = observe(sprint)
                            self.assertIn(case, causes)
                            self.assertLess(actual, good)
                        for sprint in (start - 1, end + 1):
                            self.assertNotIn(case, observe(sprint)[2])
                        swap = "PR-Alpha" if case == 1 else "C-510"
                        self.assertNotIn(case, observe(start, settings={**recipe, material: swap})[2])
                        if case == 1:
                            conditioned = {**recipe, "etch_state": "conditioned"}
                            self.assertNotIn(case, observe(start, settings=conditioned)[2])
