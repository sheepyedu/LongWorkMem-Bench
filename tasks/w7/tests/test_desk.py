import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from tasks.w7.business import History, orders, terms
from tasks.w7.ledger import close, create, submit
from tasks.w7.production import dispatch, optimal


class Desk(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "host.sqlite"
        create(self.db)

    def endorse(self, day):
        if day == 2:
            for code in ("HLS-C", "PGR-Q", "QA-A", "SRV-14"):
                submit(self.db, day, code, "endorse", {"instrument": code})

    def test_cash_bridge(self):
        for day in range(1, 9):
            self.endorse(day)
            if day == 3:
                submit(
                    self.db,
                    day,
                    "claim",
                    "file_refund",
                    {"usd": 240000, "declarations": ["EX-310", "EX-417"]},
                )
            state = close(self.db, day)
        self.assertEqual(state["cash"], 1280000)
        self.assertEqual(state["frozen_through"], 0)

    def test_quota_and_parallel_retry(self):
        def ask(_):
            return submit(self.db, 1, "ref", "bank_preview", {"draw": 0})

        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            ids = {r["receipt"] for r in pool.map(ask, range(4))}
        self.assertEqual(len(ids), 1)
        for n in range(3):
            submit(self.db, 1, str(n), "spot_quote", {"material": "RM-A-Sub"})
        with self.assertRaisesRegex(ValueError, "quota"):
            submit(self.db, 1, "again", "clarify_mail", {"client": "C01"})
        close(self.db, 1)
        with self.assertRaisesRegex(ValueError, "Closed"):
            ask(0)
        self.assertEqual(
            submit(self.db, 2, "ref", "bank_preview", {"draw": 0})["receipt"],
            "M-02-0001",
        )

    def test_recall_neighbors(self):
        self.assertEqual(History().affected(), {"C02", "C03", "C08"})
        self.assertEqual(
            History(c05_stock=19).affected() - History().affected(), {"C05"}
        )
        self.assertFalse(History().waiver("C03"))
        self.assertTrue(History(plant_a_c03=True).waiver("C03"))
        for d in range(1, 5):
            self.endorse(d)
            close(self.db, d)
        submit(
            self.db,
            5,
            "bad",
            "serve",
            dict(client="C01", to="legal@helios.example", reference="QA-RCL-8841"),
        )
        state = close(self.db, 5)
        self.assertEqual(state["canceled"], ["C01"])
        self.assertEqual(len(state["violations"]), 4)

    def test_prices(self):
        def parity(client, pct, fee, h=History()):
            return terms(client, pct, fee, 2400000, 9200000, h)

        self.assertEqual(parity("C09", 10, 60000), 1150000)
        self.assertEqual(parity("C09", 10, 60000, History(acquired=False)), 0)
        self.assertEqual(parity("C07", 12, 0), 0)
        self.assertEqual(parity("C09", 8, 0), 0)

    def test_solver_and_ordered_dispatch(self):
        for day in (1, 5, 9):
            jobs = orders(day, True, True)
            previous = {"L1": "Chem", "L3": "Coat"}
            rivals = {"L1": day - 2}
            value, plan = optimal(jobs, day, previous, rivals)
            actual = dispatch(jobs, day, plan, previous, rivals)
            self.assertEqual(actual[1], [])
            self.assertEqual(actual[-1], value)
        jobs = orders(9)
        plan = {"L1": ["W09-C04", "W09-C01"], "L3": ["W09-C04"]}
        result = dispatch(jobs, 9, plan, {}, {})
        self.assertEqual(list(result[0]), ["W09-C04"])
        self.assertEqual(len(result[1]), 2)

    def test_one_business_day_late_changes_bank_value_date(self):
        for day in (1, 2, 3):
            self.endorse(day)
            close(self.db, day)
        payload = {"entries": ["EX-310", "EX-417"], "usd": 240000}
        submit(self.db, 4, "late", "file_refund", payload)
        with self.assertRaisesRegex(ValueError, "already filed"):
            submit(self.db, 4, "duplicate", "file_refund", payload)
        for day in range(4, 11):
            s = close(self.db, day)
            if day == 8:
                self.assertEqual((s["cash"], s["frozen_through"]), (1040000, 12))
        self.assertEqual(s["cash"], 1280000)

    def test_refund_visible_before_month_end_decision(self):
        from tasks.w7.office import statement

        for day in range(1, 8):
            self.endorse(day)
            if day == 3:
                submit(
                    self.db,
                    3,
                    "filing",
                    "file_refund",
                    {"usd": 240000, "entries": ["EX-310", "EX-417"]},
                )
            frozen = close(self.db, day)
        self.assertEqual(frozen["cash"], 1040000)
        bank = statement(self.db, 8, "bank")
        self.assertEqual(bank["cash"], 1280000)
        self.assertEqual(bank["posted"][-1]["shift"], 8)
        self.assertEqual(close(self.db, 8)["cash"], 1280000)
