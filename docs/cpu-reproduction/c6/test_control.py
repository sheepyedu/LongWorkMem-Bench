"""Offline checks for C6. No Docker, source checkout or binary dependencies."""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("c6_control_check", ROOT / "check.py")
control = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(control)


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "local.json").read_text())

    def test_record_and_self_comparison(self):
        summary = control.check(ROOT / "local.json")
        self.assertEqual(summary["commit_p99"]["median_us"], 914.368)
        self.assertTrue(all(v == 0 for v in control.compare(summary, summary).values()))

    def test_independent_repeat(self):
        first = control.check(ROOT / "local.json")
        second = control.check(ROOT / "repeat.json")
        self.assertEqual(control.compare(first, second)["fsync_median"], 16.283)

    def test_nearest_rank_and_direction(self):
        for trial in self.data["trials"]:
            trial["ns"]["get"] = list(range(128000, 0, -1000))
        summary = control.summarize(self.data)
        self.assertEqual(summary["get_p99"]["median_us"], 127)
        self.assertEqual(summary["get_median"]["median_us"], 64.5)
        self.assertGreater(control.compare(self.data["summary"], summary)["get_p99"], 0)

    def test_short_series(self):
        self.data["trials"][0]["ns"]["write"].pop()
        with self.assertRaisesRegex(ValueError, "write"):
            control.summarize(self.data)

    def test_correctness(self):
        for key in control.FIXED:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "workload"):
                trial = self.data["trials"][1]
                trial[key] = "changed"
                try:
                    control.summarize(self.data)
                finally:
                    trial[key] = control.FIXED[key]

    def test_wrong_image(self):
        self.data["components"]["image"] = "different"
        with self.assertRaisesRegex(ValueError, "components"):
            control.summarize(self.data)

    def test_thread_not_accounted(self):
        case = self.data["boundary"]["thread"]
        case["process_cpu_us"] = case["main_cpu_us"]
        with self.assertRaisesRegex(ValueError, "thread CPU"):
            control.summarize(self.data)

    def test_child_not_accounted(self):
        case = self.data["boundary"]["child"]
        case["wait4"].update(user_us=case["process_cpu_us"], system_us=0)
        with self.assertRaisesRegex(ValueError, "child CPU"):
            control.summarize(self.data)


if __name__ == "__main__":
    unittest.main()
