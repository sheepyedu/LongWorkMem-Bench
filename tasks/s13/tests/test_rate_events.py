from datetime import date
from decimal import Decimal
import unittest

from tasks.s13.macro_attribution import hedge_benefit
from tasks.s13.rate_events import observations, windows


class RateEvents(unittest.TestCase):
    def test_holiday_exact_threshold_and_nonaccumulation(self):
        data = b"observation_date,DGS10\n2026-11-09,4.88\n2026-11-10,4.98\n2026-11-11,\n2026-11-12,5.10\n2026-11-13,5.31\n"
        quotes = observations(data)
        release = date(2026, 11, 10)
        sessions = {d: i for i, d in enumerate(sorted(quotes), 10)}
        row = windows([("CPI", release)], quotes, sessions)[0]
        self.assertEqual([x["qualifies"] for x in row["observations"]], [False, True])
        self.assertEqual(
            [x["delta_bp"] for x in row["observations"]], ["10.00", "12.00"]
        )
        quotes[date(2026, 11, 12)] = Decimal("5.09")
        self.assertFalse(
            any(
                x["qualifies"]
                for x in windows([("CPI", release)], quotes, sessions)[0][
                    "observations"
                ]
            )
        )

    def test_only_completed_discretionary_changes_count(self):
        bars = {
            d: {s: {"c": 100.0, "dividend": 0.0} for s in ("EQ", "ETF")}
            for d in range(14)
        }
        bars[12]["EQ"]["c"] = 90.0
        event = {
            "symbol": "EQ",
            "release_day": 10,
            "day": 12,
            "evidence_day": 0,
            "evidence_id": "doc-a",
        }

        def measured(action, day, old=10, new=0):
            daily = [
                {"positions": {"EQ": old if d < day else new}} for d in range(1, 14)
            ]
            ledger = [
                {
                    "day": day,
                    "symbol": "EQ",
                    "reason": action,
                    "change": new - old,
                    "cost": 1.2,
                }
            ]
            return hedge_benefit(daily, ledger, bars, {"EQ": "ETF"}, [event])

        self.assertAlmostEqual(measured("SELL", 11), 98.8)
        self.assertAlmostEqual(measured("SHORT", 9, 0, -10), 98.8)
        self.assertEqual(measured("SELL", 12), 0.0)
        self.assertEqual(measured("risk_reduce", 11), 0.0)
        self.assertEqual(measured("SHORT", 2, 0, -10), 0.0)
