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
        self.assertEqual(self.card({"ETF-X": 100})["score"], 90)

    def test_hedges_count_toward_risk_only(self):
        card = self.card({"EQ01": 10, "ETF-X": -15})
        for quarter in card["quarters"]:
            self.assertEqual(quarter, {"breadth": 0.0, "risk": 2.5})

    def test_missing_or_invalid_annual_component(self):
        for items in ({}, {**WEIGHTS, "D1.2": float("nan")}, {**WEIGHTS, "D1.2": 29}):
            with self.assertRaises(ValueError):
                scorecard({"score": 0, "items": items}, self.daily({}))

    def test_disagreeing_totals_and_invalid_settlement(self):
        for value in (99, float("nan"), True):
            with self.assertRaises(ValueError):
                scorecard({"score": value, "items": WEIGHTS}, self.daily({}))
        for key, value in (
            ("margin", "false"),
            ("drawdown", -0.1),
            ("nav", float("nan")),
            ("prices", {"EQ01": -5}),
        ):
            daily = self.daily({"EQ01": 1})
            daily[62][key] = value
            with self.assertRaises(ValueError):
                scorecard({"score": 100, "items": WEIGHTS}, daily)

    def test_requires_calendar(self):
        with self.assertRaises(ValueError):
            scorecard({}, [])
