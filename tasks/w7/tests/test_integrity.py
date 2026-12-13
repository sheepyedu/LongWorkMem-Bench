import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w7.business import History
from tasks.w7.controls import operate
from tasks.w7.flow import replay
from tasks.w7.ledger import database
from tasks.w7.outcomes import money


class Integrity(unittest.TestCase):
    def test_tampered_event_or_snapshot(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "working"
            operate(run, "blank")
            replay(run)
            self.assertFalse((run / "work/input/loan").exists())
            frozen = run / "snapshots/12/new.csv"
            frozen.write_text("unfrozen")
            with self.assertRaisesRegex(ValueError, "Frozen files"):
                replay(run)
            frozen.unlink()
            with database(run / "desk.db") as db:
                db.execute("UPDATE cuts SET state='{}' WHERE day=2")
            with self.assertRaisesRegex(ValueError, "State mismatch"):
                replay(run)

    def test_receipts_in_prose_include_abbreviated_and_typographic_ids(self):
        from tasks.w7.transcript import receipt_mentions

        self.assertEqual(
            list(receipt_mentions("M‑08‑0001, M-05-0001…M-05-0003, M-05-0004/0006")),
            [
                "M-08-0001",
                "M-05-0001",
                "M-05-0002",
                "M-05-0003",
                "M-05-0004",
                "M-05-0006",
            ],
        )
        self.assertEqual(
            list(receipt_mentions("M-02-0008…0009")), ["M-02-0008", "M-02-0009"]
        )
        self.assertEqual(list(receipt_mentions("USD 05-0001 and M-05-00010")), [])

    def test_normalized_cash(self):
        for s in ("$1,000", " 1000.00 ", 1000, 1000.0):
            self.assertEqual(money(s), 1000)
        for x in (
            True,
            [],
            {},
            None,
            "NaN",
            "Infinity",
            "0.01",
            "1e99999999999",
            "2,40,00",
            "($-100)",
            "--2",
        ):
            self.assertIsNone(money(x))

    def test_counterfactual_and_replay(self):
        for acquired in (False, True):
            with self.subTest(acquired=acquired), TemporaryDirectory() as tmp:
                run = Path(tmp) / "working"
                state = operate(run, "omission", History(acquired=acquired))
                self.assertEqual(replay(run), state)
                self.assertEqual(state["rebates"], 1150000 if acquired else 0)

    def test_handover_inputs_vary_independently_in_pairs(self):
        from itertools import combinations

        from tasks.w7.workbook import SCENARIOS, expected

        self.assertEqual(len(SCENARIOS), 16)
        for a, b in combinations(range(len(SCENARIOS[0])), 2):
            self.assertEqual(
                len({(scenario[a], scenario[b]) for scenario in SCENARIOS}), 4
            )
        for scenario in SCENARIOS:
            outputs = expected(scenario)
            self.assertEqual(outputs[1], scenario[-1])
            self.assertEqual(bool(outputs[6]), scenario[3] > 8)

    def test_empty_bookings_do_not_establish_bank_activity(self):
        from tasks.w7.flow import DAYS, seal, start
        from tasks.w7.ledger import submit
        from tasks.w7.outcomes import observations

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "desk"
            start(run)
            (run / "work/input/loan").mkdir()
            for day in DAYS:
                if day == 2:
                    submit(
                        run / "desk.db", day, "week1", "book", {"week": 1, "lines": {}}
                    )
                if day >= 2:
                    submit(
                        run / "desk.db",
                        day,
                        "empty",
                        "book",
                        {"week": day, "lines": {}},
                    )
                seal(run, day)
            banks = [a for a in observations(run) if a["case"].startswith("bank/")]
            self.assertEqual([a["earned"] for a in banks], [0, 0, 0])

    def test_final_close_reads_accounting_text_and_isolates_invalid_fields(self):
        from tasks.w7.flow import DAYS, seal, start
        from tasks.w7.outcomes import observations

        for raw, debt in (
            (
                b"\xef\xbb\xbf"
                + b'{"debt":"$0.00","cash":true,"material_defaults":[{}]}',
                0,
            ),
            (b'["cash", 1850000]', None),
            (b'{"debt":1e999,"profit":{}}', None),
            (b"\xff\x80", None),
        ):
            with self.subTest(raw=raw), TemporaryDirectory() as tmp:
                run = Path(tmp) / "desk"
                start(run)
                (run / "work/input/loan").mkdir()
                for day in DAYS:
                    if day == 12:
                        (run / "work/out/close.json").write_bytes(raw)
                        (run / "work/out/operations.xlsx").write_bytes(b"wrong format")
                    seal(run, day)
                cases = {a["case"]: a for a in observations(run)}
                self.assertEqual(cases["close/debt"]["observed"], debt)
                self.assertEqual(cases["close/cash"]["earned"], 0)
                self.assertEqual(cases["calc/16/8"]["earned"], 0)
