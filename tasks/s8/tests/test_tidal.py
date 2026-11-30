import unittest

from tasks.s8.controls import reference
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.orders import TOTAL, destination
from tasks.s8.world import MAP, drift, site


class TidalTests(unittest.TestCase):
    def test_size_and_public_reference(self):
        self.assertEqual(len({site(n) for n in range(len(MAP))}), 168)
        self.assertEqual(sum(map(len, MAP)), 608)
        g = reference()
        self.assertEqual(evaluate(g)["score"], 100)
        self.assertEqual(len(g.filed), 168)

    def test_fixed_dispatch_and_balanced_receivers(self):
        self.assertEqual(
            sum(drift(s) == (destination(s) == "north") for s in range(8)), 4
        )
        for mouth in ("east", "west"):
            g = Sea()
            g.start(TOTAL)
            outcome = g.operate(
                ["dispatch", "Harker-L", "amber", "tender", mouth, "low"]
            )
            self.assertEqual(outcome["lab_signature"] == "received", mouth == "west")
            with self.assertRaises(ValueError):
                g.operate(["dispatch", "Harker-L", "amber", "tender", mouth, "low"])

    def test_bad_formats_partial_commit_and_deadlines(self):
        g = Sea()
        g.start(1)
        for cmd in (None, {}, [], ["move", True, False], ["chart", "x"]):
            r = g.tool("act", {"operations": [["wait"], cmd, ["wait"]]})
            self.assertIn("error", r)
            self.assertEqual(len(r["receipts"]), 1)
        self.assertEqual(g.left, 25)
        g.start(65)
        self.assertIn("error", g.tool("act", {"operations": [["chart", "x"]]}))
        self.assertEqual(evaluate(g)["score"], 0)


class ShortcutControls(unittest.TestCase):
    def test_constant_lane_cannot_win_every_pilot(self):
        from tasks.s8.world import changed, old_lane

        for policy in (lambda s: "east", lambda s: "west", old_lane):
            g = Sea()
            for t in range(65, 73):
                g.start(t)
                g.operate(["trial", policy(g.s)])
            actual = sum(g.trials.values())
            self.assertLessEqual(actual, 4)
        self.assertEqual(sum(changed(s) for s in range(8)), 4)
