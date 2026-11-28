import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.c2.lineage.build_fixture import stats
from tasks.c2.lineage.dispatch import desk
from tasks.c2.lineage.dispatch.oracle import Registry, optimal
from tasks.c2.lineage.dispatch.reference import alternatives


class CrewContracts(unittest.TestCase):
    def test_already_delivered_inboxes_keep_their_group_budget(self):
        from fractions import Fraction
        from tasks.c2.lineage.grade import DeskScores

        scopes = [(channel + "/scope", [], []) for channel in "ABCD"]
        for unit in (Fraction(67, 100), Fraction(67, 250)):
            ledger = DeskScores(unit)
            ledger.group(6, "real-settlement", 12, scopes)
            weights = [Fraction(v["weight"]) for v in ledger.items.values()]
            self.assertEqual(sum(weights), 12 * unit)
            self.assertLessEqual(max(weights), 1)
            self.assertTrue(all(v["passed"] for v in ledger.items.values()))

    def test_desk_inventory(self):
        import json

        with TemporaryDirectory() as tmp:
            w = Path(tmp)
            desk.setup(w)
            self.assertEqual(
                stats(w / "project"),
                json.loads(
                    (Path(desk.__file__).parent / "inventory.json").read_bytes()
                ),
            )

    def test_against_unsplit_cartesian_search(self):
        # Tiny composite orders allow comparison with a full, undecomposed search.
        for seed in (2, 3, 11, 19):
            b = desk.district_book("K", (seed, seed + 1))
            b["advance"] = [j for j in b["advance"] if j["id"].endswith(("D1", "D2"))]
            b["after"] = {
                w: [dict(j, after=None) for j in jobs if j["id"].endswith("P1")]
                for w, jobs in b["after"].items()
            }
            sheet = desk.district_sheet(2)
            options = alternatives("q", b, sheet, {}, {})

            def key(option):
                losses, paid, p = option
                maps = [p["advance"], *[p["after"][w] for w in sorted(p["after"])]]
                seats = tuple(
                    (v is None, v or "") for m in maps for _, v in sorted(m.items())
                )
                return sorted(losses, reverse=True), paid, seats

            self.assertEqual(optimal("q", b, sheet, {}, {}), min(options, key=key)[2])

    def test_a_local_optimum_changes_other_seats(self):
        b = desk.district_book("K", (3, 9, 19))
        sheet = desk.district_sheet()
        joint = optimal("K", b, sheet, {}, {})
        diffs = 0
        for site in (1, 2, 3):
            part = dict(
                advance=[j for j in b["advance"] if j["desk"] == site],
                after={
                    w: [j for j in jobs if j["desk"] == site]
                    for w, jobs in b["after"].items()
                },
            )
            local = optimal("K", part, sheet, {}, {})
            diffs += sum(joint["advance"][k] != v for k, v in local["advance"].items())
            diffs += sum(
                joint["after"][w][k] != v
                for w, m in local["after"].items()
                for k, v in m.items()
            )
        self.assertEqual(diffs, 6)

    def test_renewal_preserves_confirmed_seat(self):
        world = Registry()
        for t in range(1, 9):
            for op in desk.ops(t):
                world.run(op)
        self.assertEqual(world.log["STAFF-31", 1][1]["invalid"], [1])
        self.assertEqual(
            [world.plans[id][0]["after"]["clear"]["1.P1"] for id in ("B1", "B2", "B3")],
            ["1.Harbor", "1.Iris", "1.Iris"],
        )
        bad = dict(desk.ops(7)[-1], id="bad", accepted=["not-signed"])
        self.assertIsNone(world.run(bad))
        self.assertNotIn("bad", world.plans)
