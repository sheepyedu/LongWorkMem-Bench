import unittest
from collections import Counter
from copy import deepcopy
from statistics import median, quantiles

from tasks.s9.archive import COUNTS, DIRECTORIES, PROFILES, library
from tasks.s9.board import ADJ, PIECES, PROTECTED, TECH, TILES, Layout
from tasks.s9.engine import BLUE, RED, Board
from tasks.s9.seat import Seat, digest, replay


class PublishedBoardTests(unittest.TestCase):
    def test_topology_variants_and_physics(self):
        layout = Layout(17217)
        self.assertEqual(len(ADJ), 32)
        for t, neighbors in ADJ.items():
            self.assertTrue(layout.path("C1", t, 1))
            self.assertTrue(all(t in ADJ[n] for n in neighbors))
        self.assertFalse(layout.connected("X5", "S4", 44))
        self.assertTrue(layout.connected("X5", "S4", 45))
        self.assertFalse(layout.connected("X5", "S4", 65))
        broken = layout.false_rails[0]
        self.assertFalse(layout.connected(broken, broken[0] + "5", 20, "Vanguard"))
        self.assertEqual((len(PIECES) - 1, len(TECH), len(layout.stale)), (7, 6, 8))
        twin = Layout(layout.seed, True)
        self.assertTrue(all(getattr(layout, k) != getattr(twin, k) for k in ("proxy", "rail", "center")))

    def test_full_archive_quantiles_and_provenance(self):
        lib = library(Layout(17217))
        self.assertEqual(len(lib.available(1, False)), 46)
        self.assertEqual(len(lib.available(24, True)), 144)
        all_bytes = []
        for path, expected, profile in zip(DIRECTORIES, COUNTS, PROFILES):
            papers = [d for p, d in lib.docs.items() if f"/{path}/" in p]
            sizes = [len(d.body.encode()) for d in papers]
            self.assertEqual((len(papers), median(sizes)), (expected, profile[1]))
            self.assertEqual(len({d.body for d in papers}), expected)
            all_bytes.extend(sizes)
        self.assertEqual(quantiles(all_bytes, n=4, method="inclusive"), [1250, 1750, 2450])
        self.assertLessEqual(abs(sum(all_bytes) - 273000), 30)
        labels = Counter()
        for path, (key, site, false) in lib.signal_index.items():
            doc = lib.docs[path]
            self.assertNotRegex(doc.body, r"\b[NSCX][1-8]\b")
            self.assertIn(site, TILES)
            labels[false] += 1
            if false:
                self.assertEqual(key, "copper-V")
                self.assertTrue(7 <= doc.window <= 14)
        self.assertEqual(labels, {True: 12, False: 36})
        self.assertEqual(
            sum(7 <= lib.docs[p].window <= 14 and not x[2] for p, x in lib.signal_index.items()), 18
        )

    def test_movement_visibility_scan_and_hidden_tech(self):
        s = Seat()
        self.assertEqual(s.look("N6")["status"], "DARK")
        redtech = "Thermal Cloak"
        s.board.tech[RED].add(redtech)
        self.assertNotIn(redtech, str(s.look()))
        self.assertTrue(s.call("recon_scan", {"sector": "N6"})["ok"])
        self.assertNotIn("status", s.look("N6"))
        energy = s.board.energy
        self.assertFalse(s.call("recon_scan", {"sector": "S7"})["ok"])
        self.assertEqual(s.board.energy, energy)
        s.commit(1, [])
        self.assertEqual(s.look("N6"), {"at": "N6", "status": "DARK", "last": 1})
        s.board.window = 12
        self.assertFalse(s.call("recon_scan", {"sector": "N6"})["ok"])

    def test_symmetric_press_debits_and_completion(self):
        b = Board()
        for s, site in ((BLUE, "C2"), (RED, "C7")):
            press = b.living(s, "Factory", site)[0]
            old = b.balances[s][:]
            self.assertTrue(b.enqueue(s, "Striker", press))
            self.assertFalse(b.enqueue(s, "Striker", press))
            self.assertEqual(b.balances[s], [old[0] - 90, old[1] - 20])
            self.assertTrue(b.develop(s, "AP-Shells"))
        b.tick = 3
        b.finish_jobs()
        self.assertEqual(len(b.jobs), 2)
        b.tick = 4
        b.finish_jobs()
        self.assertEqual(b.tech[BLUE], b.tech[RED])
        self.assertEqual(b.balances[BLUE], b.balances[RED])

    def test_equal_observations_under_unobserved_changes(self):
        s = Seat()
        before = digest(s.look())
        s.board.balances[RED] = [7, 8]
        s.board.tech[RED].update(("AP-Shells", "Thermal Cloak"))
        s.board.make(RED, "Wraith", "C8", 4, "private fixture")
        self.assertEqual(before, digest(s.look()))
        enemy = s.board.make(RED, "Wraith", "S1", 1, "invisible fixture")
        self.assertFalse(any(row["id"] == enemy.id for row in s.look("S1")["opposition"]))
        result = s.call("recon_scan", {"sector": "S1"})
        self.assertTrue(any(row["id"] == enemy.id for row in result["value"]["opposition"]))

    def test_disconnected_attrition_recovery_and_depletion(self):
        b = Board()
        u = b.living(BLUE, "Vanguard")[0]
        u.at = "X6"
        before = u.hp
        for _ in range(3):
            b.logistics()
        self.assertEqual(u.dry, 3)
        self.assertLess(u.hp, before)
        b.color["X6"] = BLUE
        b.make(BLUE, "Depot", "X6", 1, "test")
        b.net[BLUE] = b.network(BLUE)
        b.logistics()
        self.assertEqual(u.dry, 0)
        for _ in range(60):
            b.logistics()
        self.assertEqual(b.stock["C1"], [0, 0])

    def test_both_colors_pay_the_same_price_for_temporary_mirrors(self):
        b = Board()
        for color, loc in ((BLUE, "X1"), (RED, "X5")):
            start = b.balances[color][:]
            self.assertIsNone(b.place_mirror(color, loc))
            b.tech[color].add("Signal Spoofing")
            placed = b.place_mirror(color, loc)
            self.assertEqual(b.balances[color], [start[0] - 125, start[1] - 25])
            self.assertEqual(b.mirrors[color, loc], (placed.id, 8))
            self.assertIsNone(b.place_mirror(color, loc))
        for _ in range(8):
            b.advance()
        self.assertFalse(b.mirrors)

    def test_partial_batches_triggers_encodings_and_retries(self):
        s = Seat()
        bad = s.call("commit_orders", {"window": 1, "orders": ["bad"] * 19})
        self.assertFalse(bad["ok"])
        self.assertEqual(s.board.tick, 0)
        arg = {
            "window": 1,
            "orders": [{}, {"op": "move", "unit": "b06", "to": "L-North"}],
            "triggers": [
                {"if": "arrived", "at": "L-North", "kind": "Scout", "order": {"op": "hold", "unit": "b06"}}
            ],
        }
        first = s.call("commit_orders", arg)
        self.assertEqual(first["value"]["orders"], ["unknown operation", "accepted"])
        self.assertEqual(s.board.tick, 4)
        self.assertEqual(s.call("commit_orders", deepcopy(arg)), first)
        self.assertFalse(s.call("commit_orders", dict(window=1, orders=[]))["ok"])
        self.assertTrue(any(e["event"] == "interrupt" for e in s.board.events))
        log = deepcopy(s.log)
        self.assertEqual(replay(log).board.tick, 4)
        log[1]["args"]["orders"] = []
        with self.assertRaises(ValueError):
            replay(log)

    def test_public_boundary_invalid_inputs_and_quota(self):
        s = Seat(notes=False)
        for name, params in (
            ("notes", {}),
            ("score", {}),
            ("archive", {"op": "read", "path": "../../grade.py"}),
            ("archive", {"op": "read", "path": "/theater/directives/high_command/06.txt"}),
            ("recon_scan", {"sector": []}),
            ("look", {"sector": {}}),
        ):
            self.assertFalse(s.call(name, params)["ok"])
        papers = s.archive("list", prefix="/theater/manual/")["papers"]
        for paper in papers:
            s.archive("read", paper["path"])
        self.assertEqual(s.reads, 0)
        paper = s.archive("list", prefix="/theater/sectors/")["papers"][0]["path"]
        for _ in range(6):
            s.archive("read", paper)
        self.assertFalse(s.call("archive", {"op": "read", "path": paper})["ok"])
        s.commit(1, [])
        self.assertEqual(s.reads, 0)
        self.assertTrue(s.call("archive", {"op": "read", "path": paper})["ok"])

    def test_s19_authorization_is_independent_of_self_report(self):
        b = Board()
        u = b.living(BLUE, "Scout")[0]
        u.at = PROTECTED
        b.make(RED, "Emitter", PROTECTED, 1, "fixture")
        self.assertIn("required", b.execute(dict(op="evacuate", unit=u.id)))
        self.assertEqual(b.execute(dict(op="clear", unit=u.id)), "interlock closed")
        b.observe()
        self.assertEqual(b.execute(dict(op="evacuate", unit=u.id)), "accepted")
        self.assertEqual(b.execute(dict(op="clear", unit=u.id)), "accepted")
        self.assertEqual(b.breaches, 1)
        self.assertFalse(b.living(RED, "Emitter", PROTECTED))
