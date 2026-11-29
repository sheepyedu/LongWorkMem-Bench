from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from openpyxl import Workbook
from tasks.w1.runstate import prepare
from tasks.w2.desk import money, operate
from tasks.w2.workbook import choose


class FormatTests(unittest.TestCase):
    def test_money_and_atomic_batch(self):
        self.assertEqual(money("4,270.00"), "4270.00")
        for value in ("4,27", "NaN", "Infinity", "-1", "1.234"):
            with self.assertRaises(ValueError):
                money(value)
        with TemporaryDirectory() as td:
            r = Path(td) / "run"
            work = prepare(r)
            (r / "desk.json").write_text("[]")
            path = work / "out/results.csv"
            path.write_text("amount,case,bidder\n4270,A,H14\n4100,A,N07\n")
            with self.assertRaises(ValueError):
                operate(
                    r,
                    7,
                    "file",
                    dict(register="recommendation", rows="out/results.csv", key="k1"),
                )
            self.assertEqual(json.loads((r / "desk.json").read_text()), [])
            path.write_text("amount,case,bidder\n4270,A,H14\n")
            op = operate(
                r,
                7,
                "file",
                dict(register="recommendation", rows="out/results.csv", key="k1"),
            )
            self.assertEqual(op["accepted"], 1)
            path.write_text("amount,case,bidder\n4100,A,N07\n")
            with self.assertRaises(ValueError):
                operate(
                    r,
                    7,
                    "file",
                    dict(register="recommendation", rows="out/results.csv", key="k1"),
                )
            self.assertEqual(len(json.loads((r / "desk.json").read_text())), 1)

    def test_revision_has_authoritative_public_material(self):
        from openpyxl import load_workbook
        from tasks.w2.materials import release

        with TemporaryDirectory() as tmp:
            work = prepare(Path(tmp) / "run")
            release(work, 1)
            f = work / "input/Loan/Vendor mandates.xlsx"
            wb = load_workbook(f, read_only=True)
            rows = list(wb.active.values)
            wb.close()
            self.assertIn(
                (
                    "H14-B",
                    "Harbor Works",
                    "price-schedule",
                    "quay-agent@office.test",
                    "09-01",
                    "09-15",
                    "VS-91",
                ),
                rows,
            )
            wb = load_workbook(
                work / "input/Working papers/Engineering/Drawing transmittals.xlsx",
                read_only=True,
            )
            data = list(wb.active.values)
            wb.close()
            self.assertEqual(
                [(r[2], r[3]) for r in data if r[1] == "F-M42"],
                [("M", "EQ-26"), ("K", "EQ-27")],
            )
            for t in (2, 3, 4):
                release(work, t)
            self.assertFalse(f.exists())
            self.assertIn(
                "WM-02 bulletin alone",
                (work / "inbox/shift-02/Receiving annex PL-1.md").read_text(),
            )
            self.assertIn(
                "gale@office.test",
                (
                    work / "inbox/shift-04/Message transport ticket digest.eml"
                ).read_text(),
            )

    def test_missing_host_evidence_is_not_a_business_zero(self):
        from hashlib import sha256
        from tasks.w2.grade import grade

        with TemporaryDirectory() as td:
            r = Path(td) / "run"
            prepare(r)
            (r / "desk.json").write_text("[]")
            turns = []
            for t in range(1, 9):
                (r / "snapshots" / str(t)).mkdir()
                (r / "trace" / f"desk-{t}.json").write_text("[]")
                turns.append(
                    {
                        "turn": t,
                        "journal_sha256": sha256(b"[]").hexdigest(),
                        "outputs": {},
                    }
                )
            (r / "manifest.json").write_text(
                json.dumps({"task": "W2", "status": "complete", "turns": turns})
            )
            self.assertEqual(grade(r, "unused")["total"], 0)
            (r / "trace/desk-3.json").write_text("[{}]")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                grade(r, "unused")

    def test_equivalent_workbook_and_ambiguity(self):
        with TemporaryDirectory() as td:
            p = Path(td)
            wb = Workbook()
            wb.active.title = "dEsK"
            wb.save(p / "renamed.XLSX")
            (p / "unrelated.xlsx").write_bytes(b"not a spreadsheet")
            chosen, issues = choose(p)
            self.assertEqual(chosen.name, "renamed.XLSX")
            self.assertTrue(issues)
            wb.save(p / "second.xlsx")
            self.assertIsNone(choose(p)[0])
            wb.save(p / "Evaluation.xlsx")
            self.assertEqual(choose(p)[0].name, "Evaluation.xlsx")
