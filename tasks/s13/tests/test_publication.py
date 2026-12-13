from datetime import date
import unittest
from tasks.s13.positions_data import reports
from tasks.s13.exchange import Book


class Publication(unittest.TestCase):
    def test_denominator_and_revisions(self):
        parsed = date.fromisoformat
        releases = list(map(parsed, ["2026-08-11", "2026-08-25", "2026-09-10"]))
        counts = [
            (parsed("2026-07-15"), 1000, "original"),
            (parsed("2026-08-19"), 2000, "subsequent filing"),
        ]
        samples = [
            dict(settlementDate=d, currentShortPositionQuantity=250, revisionFlag=flag)
            for d, flag in [
                ("2026-07-31", None),
                ("2026-08-14", None),
                ("2026-08-31", "R"),
            ]
        ]
        got = reports(samples, counts, releases)
        self.assertEqual([r["published"] for r in got], ["2026-08-11", "2026-08-25"])
        self.assertEqual([r["pct"] for r in got], [25.0, 25.0])

    def test_quote_withdrawal_uses_existing_loan_rate(self):
        bar = dict(
            o=100.0,
            h=105.0,
            l=95.0,
            c=100.0,
            dividend=0.0,
            borrow_pct=8.0,
            borrow_qty=1000,
        )
        full = {"EQ01": bar}
        withdrawn = {"EQ01": dict(bar, borrow_pct=None, borrow_qty=0)}
        broker = Book()
        broker.advance(
            1, withdrawn, full, 1, [dict(action="SHORT", qty=100, symbol="EQ01")]
        )
        broker.advance(
            2, withdrawn, withdrawn, 3, [dict(action="SHORT", qty=1, symbol="EQ01")]
        )
        self.assertEqual(broker.positions, {"EQ01": -100})
        self.assertAlmostEqual(broker.ledger[1]["borrow_cost"], 10000 * 0.08 * 3 / 365)
        self.assertEqual(broker.ledger[2]["detail"], "borrow not available")
