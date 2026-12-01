import unittest
from tasks.s12.cards import PACK
from tasks.s12.table import Table
from tasks.s12.rules_dsl import rule


class TableTests(unittest.TestCase):
    def test_unserved_reserve_survives_adjournment(self):
        from tasks.s12.frequencies import observations

        _, first = observations(12, 18)
        self.assertEqual(first["issued"], [])
        self.assertEqual(first["pending"], [(18, 0)])
        _, second = observations(12, 19, first["pending"])
        self.assertEqual(second["issued"], [(18, 0), (19, 1)])
        self.assertEqual(second["pending"], [])

    def test_cards_and_finishes(self):
        for epoch in range(1, 25):
            t = Table(epoch, 17217)
            while not t.closed:
                legal = t.legal()
                if not legal:
                    self.assertEqual(t.no_play()["claim"], "confirmed")
                    continue
                c = legal[0]
                tag = rule(t.sitting, t.board, c, 0, t.law).tag
                t.south(c.id, tag)
                physical = t.stock + t.spent + sum(t.hands, [])
                self.assertEqual(set(physical), set(PACK))
                self.assertEqual(len(physical), len(PACK))
            self.assertLessEqual(t.board.turn, 48)
            self.assertGreaterEqual(t.board.turn, 18)
            if t.reserve_target is not None:
                self.assertIsNotNone(t.checkpoint)
                self.assertTrue(t.checkpoint["correct"])
