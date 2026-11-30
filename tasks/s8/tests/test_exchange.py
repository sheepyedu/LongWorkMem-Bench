import json
import unittest
from itertools import permutations
from random import Random

from tasks.s8 import assignment
from tasks.s8 import exchange as ex
from tasks.s8.engine import Sea
from tasks.s8.orders import prompt


class ExchangeTests(unittest.TestCase):
    def test_residual_solver_matches_brute_force(self):
        rng = Random(493)
        for n in (2, 3, 4, 5):
            for _ in range(4):
                rows = [
                    {j: rng.randrange(4, 120) for j in range(n) if rng.randrange(4)}
                    for _ in range(n)
                ]
                # Pad with uncontested lots to exercise the full rectangular problem.
                full = rows + [{i: 12} for i in range(n, 16)]
                best = min(
                    sum(
                        rows[i].get(j, ex.SPOT) if j < n else ex.SPOT
                        for i, j in enumerate(slots)
                    )
                    for slots in permutations(range(2 * n), n)
                )
                answer = assignment.cheapest(full)
                self.assertEqual(
                    sum(v for _, v in ex.settle(full, answer)), best + 12 * (16 - n)
                )

    def test_real_deadline_and_public_visibility(self):
        g = Sea()
        g.start(32)
        for key in ex.LOTS:
            row = ex.net_quotes(0, (-1,) * 16)[ex.LOTS.index(key)]
            g.operate(["tender", "store", key, ex.SLOTS[min(row, key=row.get)]])
        self.assertNotIn("best_feasible", json.dumps(g.look()))
        g.start(33)
        panel = g.look()["clearing"]["final_awards"]["store"]
        self.assertTrue(any(v["slot"] == "spot" for v in panel.values()))
        old = panel.copy()
        self.assertIn(
            "error",
            g.tool("act", {"operations": [["tender", "store", "Alder-A", "reed-1"]]}),
        )
        self.assertEqual(panel, old)
        g.start(34)
        self.assertFalse(g.look()["clearing"]["final_awards"])

    def test_continuity_eligibility_and_one_lot_amendment(self):
        for d in (1, 2):
            without = ex.net_quotes(d, (-1,) * 16)
            previous = tuple(range(16))
            discounted = ex.net_quotes(d, previous)
            for k in range(16):
                listed, changed, price = ex.sheets(d)[k]
                for j, base in listed:
                    self.assertEqual(without[k][j], price if j == changed else base)
                    self.assertEqual(
                        without[k][j] - discounted[k][j],
                        ex.REBATE if j % 4 == k % 4 else 0,
                    )
        g = Sea()
        g.start(1)
        for args in (
            ["tender", "fery", "Cinder-A", "reed-1"],
            ["tender", "store", "Cinder-A", "absent"],
        ):
            self.assertIn("error", g.tool("act", {"operations": [args]}))
        g.operate(["Tender", "Store", " cinder-a ", "Reed-2"])
        self.assertEqual(g.look()["clearing"]["draft"]["Cinder-A"], "reed-2")
        g.operate(["tender", "store", "Cinder-A", "spot"])
        self.assertNotIn("Cinder-A", g.look()["clearing"]["draft"])

    def test_all_inputs_issued_before_locks(self):
        for d in range(3):
            text = " ".join(prompt(i) for i in range(ex.OPEN[d], ex.CLOSE[d] + 1))
            for key in ex.LOTS:
                for msg in ("offer", "amendment"):
                    self.assertEqual(text.count(f"{ex.DESKS[d]} {msg} {key}:"), 1)
