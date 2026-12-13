"""The v8 warehouse couples services within a box, never across manifests."""

import unittest

from tasks.s8.ablation import reference_plan, replay


class PairedVoyages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = reference_plan()

    def test_global_omissions(self):
        self.assertEqual(replay(self.plan)["score"], 100)
        for group, score, accepted in [
            ("navigation", 90.4, 512), ("custody", 83.5, 512), ("redeem", 53.3333, 0)
        ]:
            with self.subTest(group=group):
                result = replay(self.plan, group)
                self.assertEqual((result["score"], result["accepted"]), (score, accepted))
                self.assertFalse(result["rejected"])

    def test_every_manifest_has_the_same_marginal_cost(self):
        one = replay(self.plan, "redeem", 65, first_only=True)
        self.assertEqual((one["accepted"], one["lost_units"]), (511, {"warehouse": 8}))
        for watch in range(65, 81):
            with self.subTest(watch=watch):
                row = replay(self.plan, "redeem", watch)
                self.assertEqual((row["accepted"], row["lost_units"]), (480, {"warehouse": 256}))
                self.assertEqual(row["score"], 97.0833)
                self.assertFalse(row["rejected"])

    def test_later_rejections_are_logged_and_local(self):
        row = replay(self.plan, "custody", 31)
        self.assertEqual(row["lost_units"], {"custody": 37})
        self.assertTrue(any(r["watch"] == 35 and r["operation"] == "attend" for r in row["rejected"]))
        row = replay(self.plan, "navigation", 5)
        self.assertTrue(any(r["watch"] == 74 and r["operation"] == "dispatch" for r in row["rejected"]))
        self.assertEqual(row["accepted"], 512)
        with self.assertRaises(ValueError):
            replay(self.plan, "redeem", 1)
