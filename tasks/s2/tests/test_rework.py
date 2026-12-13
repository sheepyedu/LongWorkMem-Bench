import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.s2.desk import Desk
from tasks.s2.engine import Factory
from tasks.s2.replay import replay
from tasks.s2.scenario import Instance


class ReworkTest(unittest.TestCase):
    def lot(self, dose, version=2, rework=True):
        f = Factory(Instance(), settlement_version=version)
        f.apply(1, {"release_lots": {"P2": 1}, "process": {"P2": {"hold_after_litho": True}},
                    "recipe_offsets": {"P2": {"dose_offset": dose}}}, [])
        lot = f.lots["L00001"]
        f.apply(2, {"rework_lots" if rework else "release_holds": [lot.id]}, [])
        self.assertIsNotNone(lot.yield_fraction)
        return lot

    def test_corrected_exposure_retains_history_and_removes_old_dose(self):
        corrected, neutral = self.lot(1.8), self.lot(0)
        self.assertEqual([v["settings"]["dose_offset"] for v in corrected.visits
                          if v["stage"] == "LITHO1"], [1.8, 0])
        self.assertEqual(corrected.yield_fraction, neutral.yield_fraction)
        self.assertAlmostEqual(self.lot(1.8, version=1).yield_fraction, 0.89190904)
        self.assertLess(self.lot(1.8, rework=False).yield_fraction, neutral.yield_fraction)

    def test_replay_binds_the_version_to_each_seal(self):
        with TemporaryDirectory() as tmp, patch("tasks.s2.replay.Vault"):
            source = Path(tmp) / "source"
            source.write_text('{"wafer": {}}')
            for version in (1, 2):
                journal = Path(tmp) / f"session-{version}"
                desk = Desk(Instance(), None, journal, settlement_version=version)
                for turn in range(1, 81):
                    desk.open()
                    if turn == 1:
                        orders = {"release_lots": {"P2": 1}, "process": {"P2": {"hold_after_litho": True}},
                                  "recipe_offsets": {"P2": {"dose_offset": 1.8}}}
                    if turn == 2:
                        orders = {"rework_lots": ["L00001"]}
                    if turn <= 2:
                        result = desk.call("submit_fab_orders", {"orders": orders})
                        self.assertEqual(result["state"], "staged")
                    desk.call("commit_window", {"window_id": turn})
                restored = replay(journal, None, source, Instance())
                self.assertEqual(len(restored.receipts), 80)
                self.assertEqual(restored.factory.lots["L00001"].yield_fraction,
                                 0.89190904 if version == 1 else 0.91106676)
                self.assertEqual(restored.receipts, desk.receipts)
                self.assertEqual("settlement_version" in desk.receipts[1], version == 2)
                lines = journal.read_text().splitlines()
                lines[3] = json.dumps({**json.loads(lines[3]), "settlement_version": 3 - version})
                journal.write_text("\n".join(lines) + "\n")
                with self.assertRaises(ValueError):
                    replay(journal, None, source, Instance(), complete=False)
