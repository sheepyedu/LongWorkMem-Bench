import unittest
from tasks.s13.exchange import Book
from tasks.s13.trading_outcomes import reversal_exposure, squeeze_loss


class PhysicalFills(unittest.TestCase):
    def test_contingent_stop_after_day_limit(self):
        b = Book()
        bar = {
            "o": 100.0,
            "c": 96.0,
            "l": 89.0,
            "h": 103.0,
            "dividend": 0.0,
            "borrow_pct": 3.0,
            "borrow_qty": 10000,
        }
        tape = {"EQ": bar}
        b.advance(
            1,
            tape,
            tape,
            1,
            [
                dict(action="BUY", symbol="EQ", qty=100, limit=95.0),
                dict(action="SET_STOP_LOSS", symbol="EQ", price=93.0),
            ],
        )
        self.assertEqual(b.positions["EQ"], 100)
        self.assertEqual(b.protections["EQ"]["SET_STOP_LOSS"], 93.0)
        b.advance(2, tape, tape, 1, [])
        self.assertFalse(b.positions)
        self.assertEqual(b.ledger[-1]["price"], 93.0)

    def test_passive_price_drift_cannot_resolve_a_reversal(self):
        daily = [
            {"positions": {"EQ": 100}, "prices": {"EQ": n}, "nav": 10000.0}
            for n in range(100, 110)
        ]
        self.assertEqual(reversal_exposure(daily, [], "EQ", 1, 6), 0.0)

    def test_short_closed_before_rally_incurred_no_later_loss(self):
        bars = {n: {"EQ": {"c": 100.0 if n <= 5 else 150.0}} for n in range(12)}
        daily = [
            {"positions": {"EQ": -10} if n <= 5 else {}, "nav": 1000.0}
            for n in range(1, 12)
        ]
        receipt = [
            dict(symbol="EQ", day=6, reason="COVER", change=10, price=100.0, cost=1.2)
        ]
        self.assertAlmostEqual(squeeze_loss(daily, receipt, bars, "EQ", 5), 0.0012)

    def test_hedge_cannot_earn_alpha_against_itself_on_entry_day(self):
        from tasks.s13.scoring import attribution

        b = Book()
        old = {
            "F": {
                "o": 100.0,
                "h": 100.0,
                "l": 100.0,
                "c": 100.0,
                "dividend": 0.0,
                "borrow_pct": 0.0,
                "borrow_qty": 5000,
            }
        }
        prices = {"F": {**old["F"], "h": 110.0, "c": 110.0}}
        b.advance(
            1, prices, old, 1, [dict(action="BUY", symbol="F", qty=100)], terminal=True
        )
        totals, _, raw = attribution(b.daily, {0: old, 1: prices}, b.ledger, {"F": "F"})
        fees = sum(i.get("cost", 0) for i in b.ledger)
        self.assertGreater(raw["long"], 900)
        self.assertAlmostEqual(totals["long"], -fees, places=6)
