import unittest
from tasks.s13.ticker_control import TickerSeat


class RecordingSeat:
    def request(self, row):
        self.row = row
        return {"window": 3, "positions": {"EQ01": 50}, "industry_guide": [1]}


class TickerControl(unittest.TestCase):
    def test_alias_and_order_mapping(self):
        inner = RecordingSeat()
        seat = TickerSeat(inner)
        p = seat.request({"command": "open", "window": 3})
        self.assertEqual(p, {"window": 3, "positions": {"COHU": 50}})
        seat.request(
            {
                "command": "tool",
                "tool": "portfolio_and_trade",
                "args": {
                    "op": "submit_orders",
                    "window": 3,
                    "orders": [{"symbol": "COHU", "qty": 50, "action": "SELL"}],
                },
            }
        )
        self.assertEqual(inner.row["args"]["orders"][0]["symbol"], "EQ01")
        self.assertEqual(
            seat.request({"command": "tool", "tool": "search_corpus", "args": {}}), []
        )
        self.assertIn(
            "error",
            seat.request(
                {"command": "tool", "tool": "read_document", "args": {"doc_id": "x"}}
            ),
        )
