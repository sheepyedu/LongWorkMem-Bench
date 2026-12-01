import json
from pathlib import Path
import tempfile
import unittest
from itertools import product

from tasks.c4.v5 import court, engine, oracle, paired, replay, scenario, world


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

    def test_one_signed_field_reverses_the_unique_fleet_decision(self):
        p = world.packet(5, engine.initial("east"))
        group = engine.waves(p)["D5-W11"]
        p["fleet"][11] = {"at": "Flint", "fuel": 39}
        p["forward"].update(B0311=2, B0314=5, B0320=4)
        p["credits"][11] = 16
        east = paired.attainable(p, group, "B0311", "clear")
        self.assertEqual((paired.winners(east), east[2], east[3]), ([2], 87, 73))
        p["credits"][11] = 13
        west = paired.attainable(p, group, "B0311", "clear")
        self.assertEqual(paired.winners(west), [3])

        q = world.packet(7, engine.initial("east"))
        group = engine.waves(q)["D7-W03"]
        q["fleet"][3] = {"at": "Brine", "fuel": 48}
        q["credits"][3] = 5
        for code in (1, 2):
            q["forward"]["B0399"] = code
            values = paired.attainable(q, group, "B0399", "surge")
            self.assertEqual(paired.winners(values), [code])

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

    def test_previous_edition_frozen_deliveries_keep_their_contract(self):
        from tasks.c4.grade import grade, rubric_path

        frozen = json.loads(
            (
                scenario.HERE.parents[2] / "rollout/c4/harbor-watch-terra.json"
            ).read_text()
        )
        weights = json.loads(rubric_path("4.0").read_text())
        checks = []
        for row, release in zip(frozen["rounds"], weights, strict=True):
            for check in row["checks"]:
                self.assertEqual(check["maximum"], release[check["id"]][1])
                checks.append(check)
        self.assertEqual(len(checks), 114)
        for name, field in (("evaluation", "official"), ("repeat", "repeat")):
            self.assertAlmostEqual(
                sum(c[field] for c in checks), frozen["scores"][name]["points"]
            )
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "manifest.json").write_text(json.dumps({"protocol": "tideport-4.0"}))
            with self.assertRaisesRegex(ValueError, "incompatible"):
                grade(run, run / "out", "5.0")

    def test_paid_lots_and_recovered_incidents_survive_cutoff(self):
        state = engine.initial("east")
        first = world.packet(1, state)
        decisions = {i["id"]: engine.recovery(i) for i in first["incidents"]}
        state["courier"] = engine.close_courier(first["incidents"], decisions)
        again = world.packet(2, state)["incidents"]
        carried = [i for i in again if i["id"] in decisions]
        self.assertEqual(len(carried), 4)
        self.assertTrue(
            all(i["amount"] == 0 and engine.recovery(i) == "keep" for i in carried)
        )
        # Same signed journal: change the recognition day of a correction, not the
        # original posted cash or the other day's customer-visible report.
        books = [
            dict(
                day=n,
                opening=100 * n,
                lines=[],
                rebates=[],
                fees=[],
                recovered=0,
                adjust=0,
                targetDay=n,
            )
            for n in (1, 2)
        ]
        p = dict(books=books, amendment=-7, adjustDay=1, turn=3)
        self.assertEqual(court.archives(p), {"1": [100, 93], "2": [200, 200]})
        self.assertEqual(
            court.archives(dict(p, adjustDay=2)), {"1": [100, 100], "2": [200, 193]}
        )
