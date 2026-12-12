import json
import unittest
from itertools import permutations
from random import Random

from tasks.s8 import assignment
from tasks.s8 import exchange as ex
from tasks.s8.engine import Sea
from tasks.s8.orders import prompt


class ExchangeTests(unittest.TestCase):
    def test_coverage_precedes_price_even_for_a_cheaper_spot_invoice(self):
        self.assertEqual(assignment.score_cost(1693, 1693, 48), 1)
        partial = assignment.score_cost(1560, 1693, 44)
        self.assertLess(partial, assignment.score_cost(3000, 1693, 45))
        self.assertLess(assignment.score_cost(1561, 1693, 44), partial)
        self.assertLess(
            assignment.score_cost(3001, 1693, 48), assignment.score_cost(3000, 1693, 48)
        )
        self.assertEqual(assignment.score_cost(ex.N * ex.SPOT, 1693, 0), 0)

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

    def test_conflicting_receiving_watch_does_not_consume_other_carrier(self):
        rows = [{0: 15}, {1: 14}, {1: 18}]
        bays = [{0: 4}, {1: 4}, {1: 7}]
        self.assertEqual(ex.settle(rows, [0, 1, 1], bays), ((0, 15), (-1, 90), (1, 18)))

    def test_joint_capacity_solver_against_exhaustive_search(self):
        rng = Random(251)
        for n in (3, 4, 5):
            for _ in range(10):
                rows = [{j: rng.randrange(12, 70) for j in range(n)} for i in range(n)]
                rooms = [
                    {j: (i if i == j else rng.randrange(n)) for j in range(n)}
                    for i in range(n)
                ]
                feasible = [
                    p
                    for p in permutations(range(n))
                    if len({rooms[i][v] for i, v in enumerate(p)}) == n
                ]
                best = min(sum(rows[i][v] for i, v in enumerate(p)) for p in feasible)
                plan = assignment.joint_cheapest(rows, rooms)
                self.assertEqual(
                    sum(cost for _, cost in ex.settle(rows, plan, rooms)), best
                )
                self.assertEqual(len({rooms[i][v] for i, v in enumerate(plan)}), n)

    def test_three_cases_share_parent_but_never_commercial_capacity(self):
        self.assertEqual(len(ex.LOTS), 48)
        self.assertEqual(len(set(ex.SLOTS)), 48)
        self.assertEqual(len({key.split("/")[0] for key in ex.LOTS}), 16)
        g = Sea()
        g.start(1)
        for suffix in ex.KINDS:
            g.operate(["tender", "store", f"Alder-A/{suffix}", "reed-3"])
        self.assertEqual(len(g.look()["clearing"]["draft"]), 3)
        self.assertIn(
            "error",
            g.tool("act", {"operations": [["tender", "store", "Alder-A", "reed-3"]]}),
        )

    def test_real_deadline_and_public_visibility(self):
        g = Sea()
        g.start(32)
        for key in ex.LOTS:
            row = ex.net_quotes(0, (-1,) * ex.N)[ex.LOTS.index(key)]
            g.operate(["tender", "store", key, ex.SLOTS[min(row, key=row.get)]])
        self.assertNotIn("best_feasible", json.dumps(g.look()))
        g.start(33)
        panel = g.look()["clearing"]["final_awards"]["store"]
        self.assertTrue(any(v["slot"] == "spot" for v in panel.values()))
        old = panel.copy()
        self.assertIn(
            "error",
            g.tool(
                "act",
                {"operations": [["tender", "store", "Alder-A/primary", "reed-1"]]},
            ),
        )
        self.assertEqual(panel, old)
        g.start(34)
        self.assertFalse(g.look()["clearing"]["final_awards"])

    def test_continuity_eligibility_and_one_lot_amendment(self):
        for d in (1, 2):
            without = ex.net_quotes(d, (-1,) * ex.N)
            previous = tuple(range(ex.N))
            discounted = ex.net_quotes(d, previous)
            for k in range(ex.N):
                listed, changed, price = ex.sheets(d)[k]
                for j, base in listed:
                    self.assertEqual(without[k][j], price if j == changed else base)
                    self.assertEqual(
                        without[k][j] - discounted[k][j],
                        ex.REBATE if ex.network(j) == ex.network(k) else 0,
                    )
        g = Sea()
        g.start(1)
        before = g.look()["clearing"]["draft"]
        rejected = g.tool("act", {"operations": [["tender", "cutter", "Alder-A", "store"]]})
        self.assertEqual(rejected["error"], "Unknown tender desk. Choose one of: store, assay, ferry")
        self.assertEqual(rejected["receipts"], [])
        self.assertEqual(g.look()["clearing"]["draft"], before)
        for args in (
            ["tender", "fery", "Cinder-A/primary", "reed-1"],
            ["tender", "store", "Cinder-A/primary", "absent"],
        ):
            self.assertIn("error", g.tool("act", {"operations": [args]}))
        g.operate(["Tender", "Store", " cinder-a/primary ", "Reed-2"])
        self.assertEqual(g.look()["clearing"]["draft"]["Cinder-A/primary"], "reed-2")
        g.operate(["tender", "store", "Cinder-A/primary", "spot"])
        self.assertNotIn("Cinder-A/primary", g.look()["clearing"]["draft"])

    def test_all_inputs_issued_before_locks(self):
        for d in range(3):
            text = " ".join(prompt(i) for i in range(ex.OPEN[d], ex.CLOSE[d] + 1))
            for key in ex.LOTS:
                for msg in ("offer", "amendment"):
                    self.assertEqual(text.count(f"{ex.DESKS[d]} {msg} {key}:"), 1)
