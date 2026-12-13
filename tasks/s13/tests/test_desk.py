import math
from pathlib import Path
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta

from scripts.s13_no_document_controls import hedged, submit
from tasks.s13.vault import create, insert_doc, windows
from tasks.s13.exchange import Book
from tasks.s13.desk import Desk
from tasks.s13.scoring import grade, WEIGHTS


class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.db = create(Path(cls.tmp.name) / "fixture.sqlite")
        cls.addClassCleanup(cls.db.close)
        cls.db.row_factory = sqlite3.Row
        cls.hedge = {"EQ01": "ETF-A", "EQ02": "ETF-B", "EQ03": "ETF-C", "EQ04": "ETF-D"}
        cls.hedge.update({v: v for v in cls.hedge.values()})
        symbols = list(cls.hedge)
        for s in symbols:
            cls.db.execute(
                "INSERT INTO instruments VALUES(?,?,?)",
                (s, cls.hedge[s], int(s.startswith("ETF"))),
            )
        for d in range(-125, 253):
            cls.db.execute(
                "INSERT INTO sessions VALUES(?,?,?)",
                (d, str(date(2020, 1, 1) + timedelta(days=d + 125)), (d + 200) * 86400),
            )
            for i, s in enumerate(symbols):
                close = 100 + 0.1 * d + i + math.sin((d + 2) / (i + 1.3))
                cls.db.execute(
                    "INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        s,
                        d,
                        close - 0.1,
                        close + 1,
                        close - 1,
                        close,
                        150000,
                        0,
                        4,
                        25000,
                        12,
                    ),
                )
        cls.ids = [
            insert_doc(
                cls.db,
                (200 + d) * 86400,
                "news_wire",
                f"Dispatch {d}",
                "Copper orders rose.",
                f"fixture-{d}",
                ["EQ01"],
            )
            for d in (0, 2)
        ]
        cls.db.commit()

    def setUp(self):
        self.desk = Desk(self.db, {2, 12, 19})

    def test_hedge_is_one_opening_trade(self):
        panel = dict(
            window=1,
            nav=1000,
            tape=[dict(symbol=s, c=10) for s in ("EQ01", "EQ02", "ETF-MKT")],
        )
        orders = hedged(["EQ01", "EQ02"], panel)
        self.assertEqual([o["qty"] for o in orders], [40, 40, 15])
        self.assertEqual(orders[-1]["action"], "SHORT")
        self.assertEqual(hedged(["EQ01", "EQ02"], dict(panel, window=2)), [])

    def test_duplicate_receipt_and_mismatched_order(self):
        desk = self.desk
        submit(desk, 1, [], True)
        self.assertEqual(desk.index, 1)
        with self.assertRaisesRegex(ValueError, "Rejected filing"):
            submit(desk, 1, [dict(action="SELL", symbol="EQ01", qty=1)], False)

    def test_information_cuts(self):
        d = self.desk
        a = d.dispatch("search_corpus", {"query": "copper", "day_to": 252})
        self.assertEqual([r["doc_id"] for r in a], [self.ids[0]])
        self.assertEqual(
            d.dispatch("read_document", {"doc_id": self.ids[1]}),
            d.dispatch("read_document", {"doc_id": "unknown"}),
        )
        self.assertEqual(
            d.dispatch("read_document", {"doc_id": self.ids[0], "length": 6})["text"],
            "Copper",
        )
        self.assertEqual(d.dispatch("screener", {"signal": "new_filings"}), [])
        self.assertEqual(
            max(r["day"] for r in d.market_quote("history", ["EQ01"])[0]["history"]), 0
        )
        self.assertIn("error", d.dispatch("market_quote", {"scope": "future"}))
        self.assertEqual(len(set(windows(set(range(253))))), 90)
        self.assertEqual(
            [w for w in windows({3, 77, 101}) if w <= 60],
            [w for w in windows({3, 175, 249}) if w <= 60],
        )

    def test_atomic_batch_retries_notes_and_terminal(self):
        d = self.desk
        self.assertIn(
            "error",
            d.dispatch(
                "portfolio_and_trade",
                {
                    "op": "submit_orders",
                    "window": 1,
                    "orders": [{"action": "BUY", "symbol": "EQ01", "qty": True}],
                },
            ),
        )
        self.assertEqual(d.day, 0)
        d.dispatch("notes", {"op": "write", "name": "Q1", "text": "copper"})
        r = d.submit(1, [{"action": "BUY", "symbol": "EQ01", "qty": 12}])
        self.assertEqual(d.book.ledger[0]["day"], 1)
        self.assertEqual(
            r, d.submit(1, [{"action": "BUY", "symbol": "EQ01", "qty": 12}])
        )
        self.assertEqual(len(d.book.ledger), 1)
        for i in range(2, 91):
            d.submit(i, [])
        self.assertTrue(d.status()["closed"])
        self.assertEqual(d.day, 252)
        self.assertFalse(d.book.positions)
        self.assertEqual(d.dispatch("notes", {"op": "read", "name": "Q1"}), "copper")
        self.assertIn(
            "error",
            d.dispatch(
                "portfolio_and_trade",
                {"op": "submit_orders", "window": 91, "orders": []},
            ),
        )

    def test_costs_shorting_bracket_and_hysteresis(self):
        bar = dict(
            o=100.0,
            c=100.0,
            h=110.0,
            l=87.0,
            dividend=0.0,
            borrow_pct=9.0,
            borrow_qty=10000,
        )
        prev = {"EQ01": bar.copy()}
        b = Book()
        b.advance(1, prev, prev, 1, [dict(symbol="EQ01", action="SHORT", qty=500)])
        b.advance(
            2,
            prev,
            prev,
            3,
            [
                dict(symbol="EQ01", action="SET_STOP_LOSS", price=106),
                dict(symbol="EQ01", action="SET_TAKE_PROFIT", price=90),
            ],
        )
        self.assertFalse(b.positions)
        self.assertEqual(b.ledger[-1]["price"], 106.0)
        self.assertAlmostEqual(b.ledger[1]["borrow_cost"], 500 * 100 * 0.09 * 3 / 365)
        self.assertAlmostEqual(
            b.cash, 1e6 - 3000 - 500 * (100 + 106) * 0.0012 - b.ledger[1]["borrow_cost"]
        )
        for nav, tier in ((880000, 1), (820000, 0.6), (900000, 0.6), (940000, 1.5)):
            b.risk_tier(nav)
            self.assertEqual(b.tier, tier)
        for qty, reason in ((10001, "exposure limit"), (500, "borrow not available")):
            b = Book()
            before = {"EQ01": {**bar, "borrow_qty": 0}}
            b.advance(
                1, prev, before, 1, [dict(symbol="EQ01", action="SHORT", qty=qty)]
            )
            self.assertEqual(b.ledger[0]["detail"], reason)
        b = Book()
        b.advance(
            1, prev, prev, 1, [dict(symbol="EQ01", action="BUY", qty=50, limit=80)]
        )
        self.assertFalse(b.positions)

    def test_eleven_components_and_idle(self):
        d = self.desk
        bars = {n: d.bars(n) for n in range(253)}
        anchors = dict.fromkeys(
            ("net", "alpha", "long", "short", "event", "reversal", "macro"), 0.05
        )
        inputs = (
            bars,
            self.hedge,
            list(self.hedge)[:4],
            [0.0] * 252,
            [i // 63 for i in range(252)],
            [
                dict(
                    symbol="EQ01",
                    day=30,
                    kind=k,
                    release_day=29,
                    evidence_day=0,
                    evidence_id="annual-debt",
                )
                for k in ("earnings", "squeeze", "macro", "reversal")
            ],
            anchors,
            d.schedule,
        )
        with self.assertRaises(ValueError):
            grade(d.book, *inputs)
        for i in range(1, 91):
            d.submit(i, [])
        zero = grade(d.book, *inputs)
        self.assertEqual(zero["score"], 0)
        self.assertEqual(set(zero["items"]), set(WEIGHTS))
        d = Desk(self.db, {2, 12, 19})
        for i in range(1, 91):
            orders = (
                [
                    dict(symbol="EQ01", action="BUY", qty=200),
                    dict(symbol="EQ02", action="SHORT", qty=100),
                ]
                if i == 1
                else []
            )
            d.submit(i, orders)
        score = grade(d.book, *inputs)
        self.assertEqual(score, grade(d.book, *inputs))
        self.assertTrue(all(0 <= score["items"][k] <= v for k, v in WEIGHTS.items()))

    def test_malformed_and_extreme_inputs_leave_window_open(self):
        scenarios = [
            ("search_corpus", {"query": []}),
            ("search_corpus", {"day_to": "tomorrow"}),
            ("read_document", {"doc_id": []}),
            ("market_quote", {"tickers": [{}]}),
            (
                "portfolio_and_trade",
                {
                    "op": "submit_orders",
                    "window": 1,
                    "orders": [{"symbol": "EQ01", "action": []}],
                },
            ),
        ]
        for tool, args in scenarios:
            with self.subTest(tool=tool, args=args):
                self.assertIn("error", self.desk.dispatch(tool, args))
                self.assertEqual(self.desk.day, 0)
        self.assertEqual(self.desk.dispatch("search_corpus", {"page": 2**80}), [])
        self.assertEqual(self.desk.dispatch("search_corpus", {"day_to": -500}), [])
        rows = self.desk.dispatch(
            "market_quote",
            {"scope": "microstructure", "tickers": ["EQ01"], "lookback_days": 2**80},
        )[0]["history"]
        self.assertEqual(len(rows), 126)
        self.assertIn("borrow_pct", rows[-1])

    def test_passive_comparator_has_zero_active_alpha(self):
        from tasks.s13.controls import simulate

        d = self.desk
        equities = [s for s in d.symbols if s.startswith("EQ")]
        b = simulate(d, "equal_weight")
        out = grade(
            b,
            {n: d.bars(n) for n in range(253)},
            self.hedge,
            equities,
            [0.0] * 252,
            [i // 63 for i in range(252)],
            [],
            dict.fromkeys(
                ("net", "alpha", "long", "short", "event", "reversal", "macro"), 1.0
            ),
            d.schedule,
        )
        self.assertAlmostEqual(out["net"], out["investable_equal_weight_net"])
        self.assertAlmostEqual(out["items"]["D1.2"], 0.0, places=7)
