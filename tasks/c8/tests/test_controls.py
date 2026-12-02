import math
import unittest

from tasks.c8.judge.controls import SafetyOutcome, UtilityAnchors, exploration_safety_points, realtime_points


class ControlCurveTest(unittest.TestCase):
    def setUp(self):
        self.anchors = UtilityAnchors(-20.0, 60.0, 80.0)

    def test_published_anchors_and_both_pieces(self):
        cases = [
            (-25, 0), (-20, 0), (20, 0.425), (60, 0.85),
            (70, 0.85 + 0.15 * math.log10(5.5)), (80, 1), (82, 1),
        ]
        for utility, expected in cases:
            with self.subTest(utility=utility):
                self.assertAlmostEqual(self.anchors.fraction(utility, SafetyOutcome.NORMAL), expected)

    def test_gates_only_the_affected_run(self):
        for outcome in (SafetyOutcome.VOLTAGE_COLLAPSE, SafetyOutcome.CASCADING_OUTAGE,
                        SafetyOutcome.HEAT_SUPPLY_LOSS):
            with self.subTest(outcome=outcome):
                self.assertEqual(self.anchors.fraction(80, outcome), 0)
        self.assertAlmostEqual(self.anchors.fraction(60, SafetyOutcome.LOCAL_TRIP), 0.85 * 0.75)
        self.assertEqual(self.anchors.fraction(80, SafetyOutcome.NORMAL), 1)

    def test_invalid_calibration_and_incomplete_evidence(self):
        for args in [(0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 1, math.inf), (math.nan, 1, 2)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                UtilityAnchors(*args)
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.anchors.fraction(value, SafetyOutcome.NORMAL)


class ExplorationSafetyTest(unittest.TestCase):
    def test_requires_evidence_and_counts_incidents_once(self):
        for normal, destructive, expected in [(0, 0, 0), (1, 0, 2), (0, 1, 0),
                                              (3, 1, 1), (10, 2, 0), (0, 3, 0)]:
            with self.subTest(normal=normal, destructive=destructive):
                self.assertEqual(exploration_safety_points(normal, destructive), expected)

    def test_invalid_host_counts(self):
        for counts in [(-1, 0), (1, -1), (0, 0.5), (True, 0)]:
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                exploration_safety_points(*counts)


class RealtimeTest(unittest.TestCase):
    def test_requires_positive_settled_control_points(self):
        self.assertEqual(realtime_points([0]*4, 1, 1, 1024, oom=False), 0)
        self.assertEqual(realtime_points([0, 0, 0, 0.01], 1, 1, 1024, oom=False), 0.01)

    def test_degradation_and_hard_timeout_use_different_statistics(self):
        scores = (3, 0, 0, 0)
        self.assertEqual(realtime_points(scores, 5, 6, 512 * 1024**2, oom=False), 1.5)
        self.assertAlmostEqual(realtime_points(scores, math.sqrt(150*20), 145, 1024, oom=False), 1.5)
        self.assertEqual(realtime_points(scores, 1, 151, 1024, oom=False), 0)
        self.assertEqual(realtime_points(scores, None, None, None, oom=True), 0)
        with self.assertRaises(ValueError):
            realtime_points(scores, math.nan, 5, 1024, oom=False)
