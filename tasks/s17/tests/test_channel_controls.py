"""Separate the scorer's local ceiling from the value of later service."""

import unittest

from scripts.s17_channel_controls import CASES, cap_gain, run
from tasks.s17.scenario import PUBLIC_SEED, WINDOWS


class ChannelTests(unittest.TestCase):
    def test_fixed_completion_margin(self):
        row = dict(safety_cap=35, completed_windows=WINDOWS // 2)
        self.assertEqual(cap_gain(dict(row, points_before_cap=35)), 0)
        self.assertEqual(cap_gain(dict(row, points_before_cap=34.5)), 0.25)
        self.assertEqual(cap_gain(dict(row, points_before_cap=33)), 0.5)

    def test_policy_writes_but_never_recovers_notes(self):
        base, blocked = [
            run(PUBLIC_SEED, key, **CASES[key]) for key in ("reactive", "no_notes")
        ]
        self.assertEqual(base["digest"], blocked["digest"])
        self.assertEqual(base["count"]["write"], 1)
        self.assertEqual(base["count"]["read"], 0)
        self.assertGreater(base["count"]["query_metro_vault"], 0)
        self.assertGreater(base["count"]["weekly_telemetry"], 0)

    def test_blank_corridors_prevent_dispatch(self):
        result = run(PUBLIC_SEED, "hidden", **CASES["hidden"])
        self.assertEqual(result["count"]["dispatch_trains"], 0)
        self.assertEqual(result["score"], 0)
        self.assertTrue(result["capped"])
        self.assertFalse(result["flat"])

    def test_early_cap_does_not_guarantee_final_score(self):
        active, idle = [
            run(PUBLIC_SEED, key, **CASES[key])
            for key in ("no_history", "no_history_idle")
        ]
        self.assertEqual(active["count"]["query_metro_vault"], 0)
        self.assertEqual(active["count"]["weekly_telemetry"], 0)
        self.assertEqual(active["flat"], list(range(47, WINDOWS + 1)))
        self.assertEqual(active["gain"], 0)
        self.assertEqual(active["score"], 35)
        self.assertEqual(active["windows"], idle["windows"])
        self.assertLess(idle["score"], active["score"])
        self.assertGreater(idle["gain"], 0)
