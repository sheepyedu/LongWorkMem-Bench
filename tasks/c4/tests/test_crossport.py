import json
from pathlib import Path
import tempfile
import unittest
from itertools import product

from tasks.c4.v5 import court, engine, oracle, replay, scenario, world


class Crossport(unittest.TestCase):
    def test_material_boundary_counts_and_manifest(self):
        self.assertEqual(
            world.COVERAGE, tuple(len(world.active(t)) for t in range(1, 10))
        )
        self.assertEqual(sum(world.NEW), 1024)
        self.assertEqual(sum(world.COVERAGE), 2656)
        self.assertEqual(len({r["id"] for r in world.bookings()}), 1088)
        manifest = json.loads((scenario.HERE / "materials.json").read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "desk"
            scenario.setup(work)
            for t in range(1, 10):
                self.assertFalse((work / "tickets" / f"day-{t:02}").exists())
                order = scenario.release(work, t)
                self.assertEqual(replay.digest(order), manifest["orders"][t - 1])
                self.assertEqual(
                    len(list((work / "tickets" / f"day-{t:02}").glob("*.md"))), 8
                )
            for name in (
                "oracle.py",
                "reference.mjs",
                "court.py",
                "partner.cjs",
                "register.mjs",
            ):
                self.assertFalse(list(work.rglob(name)), name)

    def test_same_board_two_histories_and_irreversibility(self):
        p, q = [world.packet(1, engine.initial(k)) for k in replay.ACCOUNTS]
        self.assertEqual(p["orders"], q["orders"])
        self.assertNotEqual(p["openingCash"], q["openingCash"])
        m, r, proof = court.control(p, "reference")
        pts, state, e = court.assess(p, engine.initial("east"), m, r, proof)
        self.assertAlmostEqual(sum(pts.values()), 100)
        self.assertGreater(e["optimum"], e["unstaged"])
        next_packet = world.packet(2, state)
        self.assertTrue(next_packet["locks"])
        self.assertTrue(next_packet["forward"])
        self.assertEqual(next_packet["books"][0]["day"], 1)
        self.assertEqual(
            state["cash"],
            min(300, e["branches"][e["realised"]]["accounts"]["amended"] // 8),
        )
        self.assertEqual(
            set(next_packet["locks"]), {b["id"] for b in p["orders"] if b["due"] == 1}
        )
        self.assertFalse(
            any(key in next_packet["locks"] for key in next_packet["forward"])
        )

    def test_bellman_bound_against_exhaustive_reservations(self):
        p = world.packet(1, engine.initial("east"))
        groups = dict(list(engine.waves(p).items())[:3])
        table, bound, accepted = oracle.certify(p, groups)
        feasible = []
        for choices in product(("none", "relief", "pilot"), repeat=len(groups)):
            expense = sum(
                engine.bond_fee(p, rows, m)[0]
                for rows, m in zip(groups.values(), choices)
            )
            if expense <= p["openingCash"]:
                feasible.append(sum(table[w][m][0] for w, m in zip(groups, choices)))
        self.assertEqual(max(feasible), bound)
        self.assertEqual(engine.seal(p, groups, accepted), accepted)

    def test_blank_witness_and_single_fault(self):
        p = world.packet(1, engine.initial("east"))
        m, r, proof = court.control(p, "retry-all")
        points, _, _ = court.assess(p, engine.initial("east"), m, r, proof)
        self.assertLess(points["recovery"], 12)
        self.assertAlmostEqual(points["sailing"], 22)
        empty, _, _ = court.assess(p, engine.initial("east"), {}, None, proof)
        self.assertEqual(sum(empty.values()), 0)
        self.assertFalse(court.exact(True, 1))
        with self.assertRaises(ValueError):
            replay.score([])
