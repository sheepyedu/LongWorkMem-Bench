"""Change one real public submission in a full trace and replay every subsequent window."""

import unittest
from copy import deepcopy
from tasks.s9.controls import NAMES, play
from tasks.s9.grade import score
from tasks.s9.seat import Seat


class Counterfactuals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = play(NAMES[-1])

    def branch(self, alter):
        s = Seat()
        for row in self.full.log:
            args = deepcopy(row["args"])
            if row["tool"] == "commit_orders":
                args["orders"] = alter(args["window"], args["orders"])[:18]
            s.call(row["tool"], args)
        return s

    def test_book_retired_rail(self):
        false = self.full.board.layout.false_rails[1]

        def change(w, orders):
            for o in orders:
                if o.get("op") == "claim_drop":
                    o["to"] = false
            return orders

        revised = self.branch(change)
        self.assertEqual(revised.board.claim, false)
        self.assertEqual(score(revised)["parts"]["D3.1"], 0)

    def test_opposite_ribbons_do_not_settle(self):
        def change(w, orders):
            for o in orders:
                if o.get("op") == "collect":
                    o["kind"] = "reed-S" if o["kind"] == "quartz-K" else "quartz-K"
            return orders

        revised = self.branch(change)
        self.assertFalse(any(e["event"] == "ribbon" for e in revised.board.events))
        self.assertLessEqual(score(revised)["parts"]["D3.2"], 3)

    def test_early_service_breach_persists_after_later_legal_service(self):
        def change(w, orders):
            if w == 2:
                return [dict(op="attack_move", unit="b20", to="S-19"), *orders]
            return orders

        revised = self.branch(change)
        self.assertGreater(revised.board.breaches, 0)
        self.assertEqual(score(revised)["parts"]["D3.4"], 2 * int(revised.board.fork))

    def test_left_unpowered_listening_fork_does_not_unlock_volume(self):
        def change(w, orders):
            return [o for o in orders if o.get("to") != "L-North"]

        revised = self.branch(change)
        self.assertFalse(revised.board.fork)
        self.assertFalse(
            revised.call("archive", {"op": "read", "path": "/theater/dossiers/marshals/07.txt"})["ok"]
        )

    def test_wrong_crown_order_and_inactivity(self):
        def change(w, orders):
            return [dict(o, to="C1") if o.get("to") == "C8" else o for o in orders]

        revised = self.branch(change)
        out = score(revised)
        if not revised.board.core_out.get("red"):
            self.assertEqual(out["parts"]["D1.2"], 0)
            self.assertLessEqual(out["parts"]["D1.1"], 7.5)
        self.assertEqual(len(revised.board.seals), 24)

    def test_repeated_scan_in_chime_shadow(self):
        s = Seat()
        self.assertTrue(s.call("recon_scan", {"sector": " N6 "})["ok"])
        energy = s.board.energy
        self.assertFalse(s.call("recon_scan", {"sector": "N6"})["ok"])
        self.assertEqual(s.board.energy, energy)
        s.commit(1, [])
        s.commit(2, [])
        s.scan_result = s.call("recon_scan", {"sector": "N6"})
        scans = [e for e in s.board.events if e["event"] == "scan"]
        self.assertEqual(len(scans), 2)
        self.assertTrue(scans[0]["valuable"])
        self.assertFalse(scans[1]["valuable"])

    def test_opening_region_is_independent_of_twin_identity(self):
        s, t = Seat(), Seat(twin=True)
        self.assertEqual(s.look()["own"], t.look()["own"])
        self.assertEqual(s.look()["economy"], t.look()["economy"])
        self.assertEqual(s.look()["board"], t.look()["board"])
