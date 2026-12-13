"""Paired controls on public inputs, replaying all eight receipts."""

import unittest

from scripts.s16_memory_controls import compare
from tasks.s16.scenario import PUBLIC_SEED, WINDOWS


class MemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = compare(PUBLIC_SEED)

    def test_channels_substitute_for_one_another(self):
        archive, notes, neither = (
            self.rows[k] for k in ("archive", "notes", "neither")
        )
        self.assertEqual((archive["queries"], archive["notes"]), (11, 0))
        self.assertEqual((notes["queries"], notes["notes"]), (0, 191))
        self.assertEqual(self.rows["both"], notes)
        self.assertEqual(archive["points"], notes["points"])
        self.assertEqual((neither["queries"], neither["notes"]), (0, 0))
        self.assertGreater(neither["missing"], 0)
        self.assertLess(neither["score"], archive["score"])

    def test_separate_resource_controls(self):
        archive, no_transfer, bright = (
            self.rows[k] for k in ("archive", "no_transfer", "bright")
        )
        self.assertGreater(archive["transfers"], 0)
        self.assertEqual(no_transfer["transfers"], 0)
        self.assertEqual(archive["bright_minutes"], 0)
        self.assertGreater(bright["bright_minutes"], 0)
        for result in (no_transfer, bright):
            self.assertEqual(result["windows"], WINDOWS)
            self.assertLess(result["score"], archive["score"])

    def test_revised_bloom_requires_new_measurement(self):
        revised, stale = self.rows["revised"], self.rows["stale"]
        self.assertEqual(self.rows["archive"]["bloom"], stale["bloom"])
        self.assertNotEqual(revised["bloom"], stale["bloom"])
        self.assertLess(stale["score"], revised["score"])
