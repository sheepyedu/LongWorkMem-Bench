from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tasks.s17.desk import Desk
from tasks.s17.network import Network
from tasks.s17.replay import replay
from tasks.s17.scenario import edge_key


class SplitAccess(TestCase):
    def test_only_components_reached_by_a_train_offer_rides(self):
        desk = Desk()
        self.addCleanup(desk.vault.close)
        desk.open()
        line = ["N01", "C01", "S01", "S03"]
        args = dict(access_from=["S03", "N01"], actions=[dict(op="line", line="West", path=line)],
                    orders=[dict(line="West", trains=["T01"], cars=1)])
        timetable = Network.timetable

        def cut(network, week, phase):
            data = timetable(network, week, phase)
            data[edge_key("C01", "S01")] = 0
            return data

        rail = desk.game.rail
        rail.trains["T01"].location = "N01"
        rail.trains["T02"].location = "S03"
        with patch.object(Network, "timetable", cut):
            result = desk.call("preview_network", args)["passenger_access"]
            self.assertEqual(result["destinations"], {"N01": ["C01"], "S03": []})
            args["orders"][0].update(trains=["T01", "T02"], bias="even")
            both = desk.call("preview_network", args)["passenger_access"]
            self.assertEqual(both["destinations"], {"N01": ["C01"], "S03": ["S01"]})
        self.assertEqual(rail.trains["T01"].location, "N01")
        self.assertIsNone(rail.trains["T01"].signature)
        self.assertFalse(desk.game.network.plans)

    def test_new_journal_roundtrip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "events"
            desk = Desk(journal=path)
            self.addCleanup(desk.vault.close)
            desk.open()
            desk.call("preview_network", {"access_from": ["S03"]})
            restored = replay(path)
            self.addCleanup(restored.vault.close)
            self.assertEqual(desk.head, restored.head)

    def test_unversioned_journal_retains_legacy_preview(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "events"
            desk = Desk(journal=path)
            self.addCleanup(desk.vault.close)
            desk.game.rail.legacy_access = True
            desk.open()
            desk.call("preview_network", {"access_from": ["S03"]})
            restored = replay(path)
            self.addCleanup(restored.vault.close)
            self.assertTrue(restored.game.rail.legacy_access)
            self.assertEqual(desk.head, restored.head)
