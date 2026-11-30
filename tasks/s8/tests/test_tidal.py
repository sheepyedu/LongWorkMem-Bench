import unittest

from tasks.s8.controls import reference
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.orders import prompt, short_record
from tasks.s8.world import MAP, site


class TidalTests(unittest.TestCase):
    def test_size_and_public_reference(self):
        self.assertEqual(len({site(n) for n in range(len(MAP))}), 126)
        self.assertGreaterEqual(sum(len(p) for p in MAP), 200)
        for arm in ("inlet", "outlet"):
            g = reference(arm)
            self.assertEqual(evaluate(g)["score"], 100)
            self.assertEqual(len(g.filed), 126)

    def test_final_pair(self):
        panels = []
        for arm, required in (("inlet", "east"), ("outlet", "west")):
            views = []
            for mouth in ("east", "west"):
                g = Sea(arm)
                g.start(66)
                views.append((g.look(), prompt(66, arm)))
                r = g.operate(
                    ["dispatch", "Firth-L", "cobalt", "tender", mouth, "high"]
                )
                self.assertEqual(r["lab_signature"] == "received", mouth == required)
                with self.assertRaises(ValueError):
                    g.operate(
                        ["dispatch", "Firth-L", "cobalt", "tender", mouth, "high"]
                    )
            panels.extend(views)
        self.assertTrue(all(p == panels[0] for p in panels))
        self.assertNotEqual(short_record("inlet"), short_record("outlet"))

    def test_bad_formats_partial_commit_and_deadlines(self):
        g = Sea("inlet")
        g.start(1)
        for cmd in (None, {}, [], ["move", True, False], ["chart", "x"]):
            r = g.tool("act", {"operations": [["wait"], cmd, ["wait"]]})
            self.assertIn("error", r)
            self.assertEqual(len(r["receipts"]), 1)
        self.assertEqual(g.left, 25)
        g.start(55)
        self.assertIn("error", g.tool("act", {"operations": [["chart", "x"]]}))
        self.assertEqual(evaluate(g)["score"], 0)

    def test_partial_credit(self):
        for action, points in [
            (["Firth-P", "cobalt", "tender", "east", "high"], 0),
            (["Firth-L", "amber", "tender", "east", "high"], 1),
            (["Firth-L", "cobalt", "tender", "west", "high"], 1),
            (["Firth-L", "cobalt", "tender", "east", "ebb"], 2),
        ]:
            g = Sea("inlet")
            g.start(66)
            g.operate(["dispatch", *action])
            self.assertEqual(
                evaluate(g, True)["items"]["dispatch"][0]["points"], points
            )


class ShortcutControls(unittest.TestCase):
    def test_constant_lane_cannot_win_every_pilot(self):
        from tasks.s8.world import changed, old_lane

        for policy in (lambda s: "east", lambda s: "west", old_lane):
            g = Sea("inlet")
            for t in range(55, 61):
                g.start(t)
                g.operate(["trial", policy(g.s)])
            actual = sum(g.trials.values())
            self.assertLessEqual(actual, 3)
        self.assertEqual(sum(changed(s) for s in range(6)), 4)
