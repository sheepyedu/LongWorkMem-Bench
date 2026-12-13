import subprocess
import sys
import unittest

from scripts.benchmark_deadline import DeadlinePolicy, run_with_wall_timeout


class DeadlineTests(unittest.TestCase):
    def setUp(self):
        self.policy = DeadlinePolicy(maximum_seconds=108000, idle_seconds=2700)

    def test_idle_boundary(self):
        self.assertIsNone(self.policy.expired(now=2999, started=100, last_activity=300))
        self.assertEqual(self.policy.expired(now=3000, started=100, last_activity=300), "idle")

    def test_wall_clock_applies_even_with_activity_and_during_grading(self):
        self.assertIsNone(self.policy.expired(now=108099, started=100, interaction=False))
        self.assertEqual(self.policy.expired(now=108100, started=100, interaction=False), "wall_clock")
        self.assertEqual(self.policy.expired(now=108100, started=100, last_activity=108100), "wall_clock")

    def test_timed_out_process_returns_control(self):
        code, reason = run_with_wall_timeout([sys.executable, "-c", "import time; time.sleep(60)"],
                                             maximum_seconds=1, stdout=subprocess.DEVNULL)
        self.assertNotEqual(code, 0)
        self.assertEqual(reason, "wall_clock")
        self.assertEqual(run_with_wall_timeout([sys.executable, "-c", "pass"], maximum_seconds=5), (0, None))
