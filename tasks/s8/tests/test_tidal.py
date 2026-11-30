import unittest

from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.orders import TOTAL
from tasks.s8.world import HULLS, MAP, site


class TidalTests(unittest.TestCase):
    def test_size_and_drafts(self):
        self.assertEqual(len({site(i) for i in range(len(MAP))}), 168)
        self.assertEqual(sum(map(len, MAP)), 608)
        self.assertEqual(len(HULLS), 4)

    def test_rejected_shapes_preserve_all_80_opening_states(self):
        commands = [
            None,
            False,
            True,
            0,
            -1,
            2.5,
            {},
            [],
            [""],
            ["move", None, "elm"],
            ["chart", "Alder Quay", "reed", "tender", "Alder Basin", {}],
            ["dispatch", "Harker-L", "amber", ["tender"], "west", "low"],
        ]
        payloads = [{"operations": [cmd]} for cmd in commands]
        payloads += [
            None,
            "",
            3,
            [],
            {"operations": None},
            {"operations": 19},
            {"operations": [["wait"]] * 21},
        ]
        for turn in range(1, TOTAL + 1):
            sea = Sea()
            sea.start(turn)
            before = sea.look()
            ticks = sea.left
            for payload in payloads:
                result = sea.tool("act", payload)
                self.assertIn("error", result)
                self.assertFalse(result.get("receipts"))
                self.assertEqual(
                    (sea.left, sea.closed, sea.look()), (ticks, False, before)
                )

    def test_bad_formats_partial_commit_and_deadlines(self):
        g = Sea()
        g.start(1)
        for cmd in (None, {}, [], ["move", True, False], ["chart", "x"]):
            r = g.tool("act", {"operations": [["wait"], cmd, ["wait"]]})
            self.assertIn("error", r)
            self.assertEqual(len(r["receipts"]), 1)
        self.assertEqual(g.left, 31)
        g.start(65)
        self.assertIn("error", g.tool("act", {"operations": [["chart", "x"]]}))
        self.assertEqual(evaluate(g)["score"], 0)
