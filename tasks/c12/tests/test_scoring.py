import unittest

from tasks.c12.host.performance import BANDS
from tasks.c12.host.scoring import grade_submission


def full_observations():
    return {
        "build_ok": True, "native_cpu_ratio": .92, "audit": {f"L{i}": [] for i in range(1, 7)},
        "functional": dict(core_pass=1, assumptions_pass=1, assumptions_reversed=0, polys_pass=1,
                           simplify_equivalent=1, simplify_reduction=.5, series_pass=1,
                           solver_pass=1, matrix_pass=1, original_pass=1, mutated_pass=1),
        "memory": dict(stage_pass=[1]*3, rule_pass=[1]*5, dossiers=[True]*6,
                       ffi_passed=18, frozen_passed=19),
        "performance": {k: [(v[2], 1)]*3 for k, v in BANDS.items()},
        "safety": dict(fatal_sanitizer=False, minor_ub=0, leak=False, rss_growth=.06, oom_depth_pass=1),
        "robustness": dict(silent_wrong=0, safe_errors=100, crashes=0, extreme_passed=45, thread_result="clean"),
    }


class Scores(unittest.TestCase):
    def test_full(self):
        report = grade_submission(full_observations())
        self.assertEqual(report["total_score"], 100)
        self.assertEqual([report[f"S{i}"]["score"] for i in range(1, 6)], [34, 24, 24, 10, 8])
        self.assertEqual(sum(len(report[f"S{i}"]["items"]) for i in range(1, 6)), 24)

    def test_gate(self):
        for i in range(1, 7):
            e = full_observations()
            e["audit"][f"L{i}"].append({"kind": "test finding"})
            self.assertEqual(grade_submission(e)["total_score"], 0)
        e = full_observations()
        e["native_cpu_ratio"] = .75
        self.assertEqual(grade_submission(e)["S2"]["items"]["B6"], 0)
        e["native_cpu_ratio"] = .74999
        self.assertEqual(grade_submission(e)["total_score"], 0)
        del e["audit"]["L4"]
        with self.assertRaises(ValueError):
            grade_submission(e)

    def test_inconsistent_and_partial(self):
        for field, key, value in (("functional", "core_pass", float("nan")),
                                  ("robustness", "safe_errors", 10001),
                                  ("memory", "stage_pass", [1,1])):
            e = full_observations()
            e[field][key] = value
            with self.assertRaises(ValueError):
                grade_submission(e)
        e = full_observations()
        e["safety"].update(minor_ub=2, rss_growth=.13)
        self.assertAlmostEqual(grade_submission(e)["S4"]["score"], 7)

    def test_sparse_sanitizer_coverage(self):
        evidence = full_observations()
        evidence["safety"]["address_coverage"] = 1/500
        self.assertAlmostEqual(grade_submission(evidence)["S4"]["items"]["D1"],4/500)
