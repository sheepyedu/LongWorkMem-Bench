"""Separate rival adaptation from car wear and replacement decisions."""

import tempfile
import unittest
from pathlib import Path

from scripts.s14_panel_controls import run
from tasks.protocol import PUBLIC_SEED
from tasks.s14.physics import OWN
from tasks.s14.season import Season
from tasks.s14.vault import build


def weekend(early):
    season = Season(PUBLIC_SEED)
    season.clock = 30
    season.lap = season.track.w1
    season.history = [
        dict(
            w1=10,
            cars={j: dict(stops=[dict(lap=11)] if i < early else []) for j in OWN},
        )
        for i in range(5)
    ]
    return season


class RivalTests(unittest.TestCase):
    def test_recent_early_stops_change_signal(self):
        low, high = weekend(3), weekend(4)
        low.history.insert(0, high.history[0])
        low.signal()
        high.signal()
        self.assertEqual(low.signals[-1]["driver"], high.signals[-1]["driver"])
        self.assertFalse(low.signals[-1]["dummy"])
        self.assertEqual(low.missions, [(low.lap + 1, low.signals[-1]["driver"])])
        self.assertTrue(high.signals[-1]["dummy"])
        self.assertEqual(high.missions, [])

    def test_cover_rival_reacts_two_laps_earlier(self):
        for count, advance in [(2, 0), (3, 2)]:
            with self.subTest(early=count):
                season = weekend(count)
                season.cars = [dict(dnf=None, comp="Medium", age=10)]
                dry = (25, 0, False)
                first = season.track.w1 + 3
                self.assertIn(0, season.pit_intents(first - advance, dry))
                self.assertNotIn(0, season.pit_intents(first - (2 - advance), dry))


class GearboxTests(unittest.TestCase):
    def test_mask_and_hold_against_visible_wear(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "master.sqlite"
            build(vault)
            visible, masked, held = [
                run(vault, Path(tmp) / "journal.jsonl", PUBLIC_SEED, case)
                for case in ("visible", "gbx_hidden", "gbx_hold")
            ]
        self.assertEqual(sum(visible["gbx_changes"].values()), 8)
        self.assertEqual(visible["causes"], {})
        self.assertEqual(masked["digest"], held["digest"])
        self.assertFalse(held["gbx_changes"])
        self.assertEqual(held["first_dnf"], 6)
        self.assertEqual(held["causes"], {"GBX": 30})
        self.assertLess(held["total"], visible["total"])
