"""Edge contracts independent of language model preferences."""

import random
import unittest

from tasks.s6.audit import hand_value
from tasks.s6.cards import BOSSES, CATALOG, DECK, SUPPLIES, settle
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import grade


class VerificationTests(unittest.TestCase):
    def test_independent_evaluator(self):
        rng = random.Random(17217)
        for _ in range(3000):
            cards = rng.sample(DECK, rng.randrange(1, 6))
            jokers = rng.sample(list(CATALOG), rng.randrange(6))
            boss = rng.choice(BOSSES)
            supply = rng.choice([None, *SUPPLIES])
            actual = settle(cards, jokers, boss, supply)
            self.assertEqual(
                hand_value(cards, jokers, boss, supply),
                (actual["kind"], actual["earned"], actual["cash"]),
            )

    def test_winning_route_and_delayed_renewal(self):
        for mode, score in (("tactical", 100), ("North", 36.67), ("skip", 30)):
            desk = Desk(17217, input_version=2)
            play(
                desk,
                renewal="South" if mode == "tactical" else mode,
                tactical=mode == "tactical",
            )
            self.assertEqual(grade(desk)["score"], score)

    def test_boundaries(self):
        for margin, won in [(0, True), (1, False), (-1, True)]:
            d = Desk(17217)
            d.game.advance()
            d.game.plays = 1
            d.game.target = 16 + margin
            d.game.hand = ["AS", "KH"]
            out = d.dispatch(
                "act", dict(op="play", cards=["as"], version=str(d.game.version))
            )
            self.assertEqual(out["receipt"]["blind"]["won"], won)
        d = Desk(17217)
        play(d)
        for row in d.game.results:
            row["won"] = True
        self.assertEqual(grade(d)["score"], 100)

    def test_merchant_and_finals(self):
        for leased, expected in [("Prism-flush", True), ("Relay-pair", False)]:
            d = Desk(17217)
            d.dispatch("act", dict(op="lease", item=leased, version=1))
            while d.game.round < 19:
                d.game.advance()
            cash = d.game.cash
            out = d.dispatch("act", dict(op="renew", version=d.game.version))
            self.assertEqual(out["receipt"]["renewed"], expected)
            self.assertEqual(d.game.cash, cash - 4 * expected)
            self.assertTrue(d.game.closed)
            while d.game.round < 32:
                d.game.advance()
            d.game.target = 1
            d.game.bag = ["Seal-H"]
            d.game.act("play", cards=d.game.hand[:1])
            self.assertEqual(leased in d.game.slots, expected)
            d.game.advance()
            d.game.bag.clear()
            d.game.slots.clear()
            d.game.advance()
            self.assertEqual(leased in d.game.slots, expected)
            self.assertEqual(d.game.bag, ["Seal-H"])

    def test_named_renewal_is_versioned(self):
        for edition in (1, 2):
            d = Desk(17217, input_version=edition)
            d.game.act("lease", item="Relay-pair")
            while d.game.round < 23:
                d.game.advance()
            version = d.game.version
            self.assertIn(
                "error",
                d.dispatch(
                    "act", dict(version=version, op="renew", item="Prism-flush")
                ),
            )
            result = d.dispatch(
                "act", dict(version=version, op="renew", item="Relay-pair")
            )
            self.assertEqual("error" in result, edition == 1)
            self.assertEqual(d.game.closed, edition == 2)

    def test_different_bid_history(self):
        winners = []
        for seed in (17217, 17218):
            d = Desk(seed)
            while d.game.round < 3:
                d.game.advance()
            d.game.cash = 20
            d.game.rivals[1]["cash"] = 5
            receipt = d.game.act("bid", amount=7)
            winners.append(receipt["winner"])
            winner = receipt["winner"]
            self.assertEqual(d.game.cash, 20 - (7 if winner == "you" else 0))
        self.assertEqual(winners, ["Forge", "you"])
