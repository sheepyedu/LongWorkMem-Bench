import unittest
from tasks.s13.process_checkpoints import scorecard, WEIGHTS


class QuarterlyTests(unittest.TestCase):
    def daily(self, positions):
        return [
            dict(
                day=i,
                nav=100,
                prices=dict.fromkeys(positions, 1),
                positions=positions,
                drawdown=0.03,
                margin=False,
            )
            for i in range(1, 253)
        ]

    def card(self, positions):
        return scorecard({"score": 100, "items": WEIGHTS}, self.daily(positions))

    def test_cash_single_and_breadth(self):
        self.assertEqual(self.card({})["score"], 80)
        self.assertEqual(self.card({"EQ01": 25})["score"], 90)
        self.assertEqual(
            self.card({"EQ01": 7, "EQ02": 7, "EQ03": 7, "EQ04": 7})["score"], 100
        )
        self.assertEqual(self.card({"ETF-X": 100})["score"], 80)

    def test_missing_or_invalid_annual_component(self):
        for items in ({}, {**WEIGHTS, "D1.2": float("nan")}, {**WEIGHTS, "D1.2": 29}):
            with self.assertRaises(ValueError):
                scorecard({"score": 0, "items": items}, self.daily({}))

    def test_requires_calendar(self):
        with self.assertRaises(ValueError):
            scorecard({}, [])
