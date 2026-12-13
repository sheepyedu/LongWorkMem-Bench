import unittest

from tasks.c12.host.performance import BANDS, band_score, correctness_gate, paired_ratio, performance_score


class PerformanceTests(unittest.TestCase):
    def test_paired_outlier(self):
        self.assertEqual(paired_ratio([(1000, 1), (100, 10), (1000, 50)]), 20)

    def test_gate(self):
        self.assertEqual(correctness_gate(10, 4.5), 0)
        self.assertAlmostEqual(correctness_gate(34, 18.2), 1)

    def test_frontiers(self):
        for i, expected in enumerate([0, 18, 24]):
            observations = {name: [(band[i], 1)] * 3 for name, band in BANDS.items()}
            self.assertAlmostEqual(performance_score(observations, 34, 24)["score"], expected)
            self.assertEqual(performance_score(observations, 0, 0)["score"], 0)

    def test_bad_observations(self):
        for bad in (0, -1, True, float("inf"), float("nan"), "2"):
            with self.assertRaises(ValueError):
                paired_ratio([(bad, 1)] * 3)
        with self.assertRaises(ValueError):
            performance_score({}, 34, 24)
        with self.assertRaises(ValueError):
            band_score(4, 2, 1, 10)

    def test_unsupported_operation_has_no_measured_ratio(self):
        groups = {name:[(full,1)]*3 for name,(_,_,full,_) in BANDS.items()}
        failed = {"valid":False,"pairs":[],"observations":[
            {"python":{"valid":True,"elapsed_ns":34},"native":{"valid":False,"phase":"workload"}}
            for _ in range(3)]}
        groups["C1"] = failed
        scored = performance_score(groups,34,24)
        self.assertIsNone(scored["items"]["C1"]["ratio"])
        self.assertEqual(scored["score"],16)
        failed["valid"] = True
        with self.assertRaises(ValueError):
            performance_score(groups,34,24)
