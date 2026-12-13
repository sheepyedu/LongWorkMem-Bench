import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from tasks.s3 import codex, replay
from tasks.s3.desk import Desk
from tasks.s3.engine import World
from tasks.s3.layout import Costs, put
from tasks.s3.rules import LEGACY_VERSION, SCALE, VERSION
from tasks.s3.scenario import Case
from tasks.s3.tests.test_bastion import BATCH


def equipped(legacy=False):
    world = World(Case(), legacy_cover=legacy)
    world.begin(1)
    world.layout.put_build(BATCH["place_blocks"][0], Costs(), 1)
    world.layout.lay(BATCH["lay_line"][0], Costs())
    world.core.stock.clear()
    world.reset_topology()
    return world


class SupplyCoverage(TestCase):
    def test_empty_route_cannot_supply_a_turret(self):
        world = equipped()
        self.assertEqual(world.valid_routes, {"feed"})
        self.assertFalse(any(world.defense_cover().values()))
        self.assertTrue(any(equipped(legacy=True).defense_cover().values()))
        put(world.core.stock, "silicon", {"mine": SCALE})
        self.assertFalse(any(world.defense_cover().values()))
        put(world.core.stock, "graphite", {"mine": SCALE})
        self.assertTrue(any(world.defense_cover().values()))
        world.valid_routes.clear()
        self.assertFalse(any(world.defense_cover().values()))

    def test_ready_magazine_or_one_round_in_flight(self):
        world = equipped()
        lane = world.layout.routes["feed"]
        lane.in_transit.append((1, {"mine": SCALE - 1}))
        self.assertFalse(any(world.defense_cover().values()))
        tower = world.layout.blocks["tower"]
        put(tower.stock, "graphite", {"mine": 1})
        self.assertTrue(any(world.defense_cover().values()))
        lane.in_transit.clear()
        self.assertFalse(any(world.defense_cover().values()))
        tower.magazines["graphite"] = 1
        self.assertTrue(any(world.defense_cover().values()))

    def test_replay_both_editions(self):
        with TemporaryDirectory() as tmp:
            vault = Path(tmp) / "codex.db"
            case = Case()
            codex.build(vault, case)
            for i, edition in enumerate((LEGACY_VERSION, VERSION)):
                log = Path(tmp) / f"journal-{i}"
                desk = Desk(case, vault, log, edition=edition)
                desk.open()
                desk.call("commit_window", {"window_id": 1})
                desk.open()
                restored = replay.replay(log, vault, case, complete=False)
                self.assertEqual(restored.prev, desk.prev)
                self.assertEqual(restored.edition, edition)
                self.assertEqual(restored.world.legacy_cover, i == 0)
                lines = log.read_text().splitlines()
                lines[-1] = json.dumps({**json.loads(lines[-1]), "edition": "foreign"})
                log.write_text("\n".join(lines) + "\n")
                with self.assertRaisesRegex(ValueError, "Mixed editions"):
                    replay.replay(log, vault, case, complete=False)
