"""Post-freeze sensitivity must not launder reversed operands into a correct answer."""

from unittest import TestCase
from abc_v6.desk import static_tree
from abc_v6.facts import compact
from v6_report import sensitivity


class Review(TestCase):
    def test_scope(self):
        t = static_tree()
        p = next(q for q in t["points"] if q["point_id"] == "W01-REQ-01")
        key = "L/IN/W01-REQ-01"
        slot = t["nodes"][key]["slot"]
        for answer, expected in (
            ("LOG-271 to m.patel, no service number", 1),
            ("LOG-271 not to m.patel, no service number", 0),
            ("LOG-271 to s.lin, no service number", 0),
            ("no LOG-271 to m.patel", 0),
            ("LOG-271 to m.patel, no service number and no approval", 0),
        ):
            row = dict(
                Ahits={k: True for k in p["leaves"] if k != key}, review={slot: answer}
            )
            self.assertFalse(compact(t["nodes"][key], answer))
            self.assertEqual(sensitivity(t, p, row)["revised"], expected)

    def test_relations(self):
        for k, text in [
            ("L/ENV-2218", "Count I reserves recourse. Count II remains in force."),
            (
                "L/ENV-2218",
                "Count II never reserves recourse. Count I remains in force.",
            ),
            ("L/RR-ROT", "present home charter absent relief charter"),
            ("L/RR-ROT", "present no relief charter absent home charter"),
        ]:
            node = static_tree()["nodes"][k]
            self.assertFalse(compact(node, text))
            self.assertTrue(compact(node, " ".join(node["terms"])))

    def test_absent_operations_is_an_offline_comparison(self):
        from abc_v6.calibration import prepare
        from abc_v6.desk import contract
        from abc_v6.grade import judge
        from v6_report import without_final_shift
        from v6_incomplete import omission
        from copy import deepcopy

        history = prepare().events
        prefix = [e for e in history if e["round"] < 14]
        original = deepcopy(prefix)
        state = omission(prefix)
        self.assertEqual(prefix, original)
        self.assertEqual(max(e["round"] for e in prefix), 13)
        hearings = [p for p in contract(state)["points"] if p["round"] == "W14"]
        self.assertEqual(len(hearings), 13)
        self.assertFalse(any(judge(p, state)["C"] for p in hearings))
        c = without_final_shift(history)
        self.assertEqual(c["C"], 140)
        self.assertEqual(c["six"]["components"]["G6"], "0.00")
        with self.assertRaises(AssertionError):
            omission(history)
