import unittest
from tasks.s12.calendar import Sitting
from tasks.s12.cards import PACK
from tasks.s12.rules_dsl import Record, enacted, rule, apply, audit


class LawTests(unittest.TestCase):
    def test_historical_pair(self):
        c = next(c for c in PACK if c.house == "Iron")
        record = Record(balance=2)
        pre, post = Sitting.at(1), Sitting.at(9)
        self.assertFalse(rule(pre, record, c, 0, enacted(1), intake=True).face)
        self.assertTrue(rule(post, record, c, 0, enacted(9), intake=True).face)

    def test_historical_cycle(self):
        block = [
            next(c for c in PACK if c.weight == "Heavy" and c.rank == n)
            for n in (1, 2, 3, 4, 5, 6)
        ]
        self.assertFalse(audit(block, Sitting.at(10), enacted(10)))
        self.assertTrue(audit(block, Sitting.at(11), enacted(11)))

    def test_calendar(self):
        self.assertEqual(sum(Sitting.at(e).upper for e in range(9, 17)), 4)
        self.assertEqual(Sitting.at(14).phase(0), 3)
        self.assertEqual(Sitting.at(11).room, "Salt")

    def test_clock_and_penalty(self):
        r = Record()
        s = Sitting.at(17)
        law = enacted(17)
        c = next(c for c in PACK if c.seal == "Double" and rule(s, r, c, 0, law).face)
        self.assertEqual(apply(s, r, c, 0, "reverse", law), "penalty_protocol")
        self.assertEqual((r.turn, r.flip, len(r.main)), (1, 3, 1))
        for _ in range(5):
            apply(s, r, PACK[0], 1, "none", law)
        self.assertEqual((len(r.audits), len(r.cycle_cards)), (1, 0))
