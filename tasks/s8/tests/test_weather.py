import unittest

from tasks.s8 import orders
from tasks.s8.controls import reference
from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.world import HULLS, passable


class Weather(unittest.TestCase):
    def test_scopes_and_expiry(self):
        for s in range(8):
            for k in (0, 1):
                t = 65 + 8 * k + s
                hits = [h for h in HULLS if orders.service(s, t, h) != "routine"]
                self.assertEqual(len(hits), 0 if k and s in (1, 4, 6) else 1)
        self.assertEqual([len(passable(2, h)) for h in HULLS], [4, 3, 2, 1])

    def test_source_state_and_relief(self):
        g = Sea()
        g.start(65)
        self.assertIn(
            "error", g.tool("act", {"operations": [["lift", "skiff", "Alder-A"]]})
        )
        self.assertIn(
            "error",
            g.tool(
                "act",
                {
                    "operations": [
                        ["dispatch", "skiff", "amber", "west", "high", "routine"]
                    ]
                },
            ),
        )
        g.operate(["relief", "skiff", "Alder-A"])
        self.assertIn(
            "error", g.tool("act", {"operations": [["follow", "skiff", "Alder Basin"]]})
        )
        st = g.look()["ships"]["skiff"]
        self.assertIn(
            "error",
            g.tool("act", {"operations": [["feeder", "skiff", st["outlet_to_chart"]]]}),
        )
        g.operate(["feeder", "skiff", st["white_pennant"]])
        r = g.operate(["dispatch", "skiff", "amber", "east", "high", "storm-window"])
        self.assertEqual(r["lab_signature"], "not received")
        v = evaluate(g)["items"]["freight"][0]
        self.assertGreater(v["points"], 0)
        self.assertLess(v["points"], v["max"])
        self.assertIn(
            "error", g.tool("act", {"operations": [["relief", "skiff", "Alder-A"]]})
        )

    def test_controls(self):
        self.assertEqual(evaluate(reference())["score"], 100)
        for options in ({"skip_release": True}, {"routine_pilots": True}):
            grade = evaluate(reference(**options))
            self.assertGreater(grade["score"], 0)
            self.assertLess(grade["score"], 100)
            self.assertEqual(grade["checks"]["chart"], 16)
            self.assertEqual(grade["checks"]["recovery"], 16)

    def test_withdrawal_and_custody(self):
        g = Sea()
        g.start(40)
        g.issued.add("Cinder-A")
        g.operate(["endorse", "Cinder-A", orders.valid_stamp(2, 0)])
        g.start(51)
        self.assertNotIn("Cinder-A", g.releases)
        g.operate(["endorse", "Cinder-A", orders.valid_stamp(2, 0)])
        g.start(67)
        g.start(68)
        self.assertIn(
            "error", g.tool("act", {"operations": [["endorse", "Cinder-A", "moss"]]})
        )
