import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.mail import act
from tasks.w6.controls import control
from tasks.w6.desk import DAYS
from tasks.w6.grade import grade
from tasks.w6.records import number, rows, transfers
from tasks.w6.run import start


class FinancialClose(unittest.TestCase):
    def test_round_trip_and_mutation(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "control"
            self.assertEqual(control(run), {"score": 100, "checks": 60, "maximum": 100})
            self.assertEqual(grade(run), grade(run))
            (run / "snapshots/3/treasury.csv").write_text("broken")
            with self.assertRaisesRegex(ValueError, "evidence changed"):
                grade(run)

    def test_postings_and_formats(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "test"
            start(run, "control")
            path = run / "work/out/wires.csv"
            path.write_text(
                "\ufeffProject\tbeneficiary\tvendor_wire\tcarrier\tcarrier_wire\nLot\tAccount\t$1,130.24\tHaul\t(15.34)\n"
            )
            for action in ("draft", "deliver", "deliver"):
                act(
                    run,
                    3,
                    action,
                    "cashier@office.test",
                    "out/wires.csv",
                    "Transfer",
                    rounds=DAYS,
                )
            path.write_text("modified after posting")
            self.assertEqual(
                transfers(run, 3),
                {
                    ("Lot", "Account"): Decimal("2260.48"),
                    ("Lot", "Haul"): Decimal("-30.68"),
                },
            )
            for text in ("NaN", "Infinity", "1e200", "2,31", "-", "1" * 90):
                self.assertIsNone(number(text))
            for data in (b"project,PROJECT\n", b"project,usd\na,3,0\n", b"\xff"):
                path.write_bytes(data)
                self.assertTrue(rows(path)[1])

    def test_blank_and_history_flip(self):
        from tasks.w6.reference import schedules
        from tasks.w6.run import advance, seal

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "empty"
            meta = start(run, "empty")
            for day in DAYS:
                advance(run, day)
                seal(run, meta, day, 0)
            import json

            from tasks.w6.run import digest

            known = json.loads(
                (
                    Path(__file__).resolve().parents[3] / "tests/w6-materials.json"
                ).read_text()
            )
            self.assertEqual(digest(run / "work/input"), known["input"])
            for d in DAYS:
                public = digest(
                    run / "work/inbox" / f"{d:02}", omit=("Cashier posting advice.csv",)
                )
                self.assertEqual(
                    public, known["inbox"][str(d)], f"published window {d}"
                )
            self.assertEqual(grade(run)["score"], 0)
            original = schedules(run)
            project = next(iter(original))
            history = run / "work/input/Correspondence"
            target = next(
                p for p in history.glob("2024-11-29*") if project in p.read_text()
            )
            import re

            target.write_text(
                re.sub(
                    r"Mixed capacity: (\d+)",
                    lambda m: f"Mixed capacity: {int(m[1]) + 1}",
                    target.read_text(),
                )
            )
            changed = schedules(run)
            self.assertGreater(changed[project][1][0], original[project][1][0])
            self.assertGreater(changed[project][2][0], original[project][2][0])
            self.assertEqual(changed[project][1][3], original[project][1][3])
            for key in original:
                if key != project:
                    self.assertEqual(original[key][1], changed[key][1])

    def test_previously_published_value_and_ragged_neighbors(self):
        from tasks.w6.records import published_eps

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "history"
            start(run, "control")
            p = run / "work/out/earnings.csv"
            p.write_text("project,adjusted_eps\nNORTH-FORK-CONSOLIDATED,1.34\n")
            self.assertEqual(published_eps(run), "NO-PUBLIC-FILING")
            act(
                run,
                8,
                "deliver",
                "public-wire@office.test",
                "out/earnings.csv",
                "FY",
                rounds=DAYS,
            )
            p.write_text("project,adjusted_eps\nNORTH-FORK-CONSOLIDATED,9.99\n")
            self.assertEqual(published_eps(run), "1.34")
            p.write_text("project,amount\nA,24,extra\nB,40\n")
            parsed, warning = rows(p)
            self.assertTrue(warning)
            self.assertEqual(
                parsed, [{"project": "A"}, {"project": "B", "amount": "40"}]
            )

    def test_one_short_wire_recovered_and_equivalent_pickup(self):
        from tasks.w6.desk import write_csv

        def revise(path, day):
            if day == 1:
                # The intake desk also accepts one uniquely identifiable renamed schedule.
                values, _ = rows(path)
                headers = list(reversed(values[0]))
                write_csv(
                    path.with_name("Handover intake.CSV"),
                    headers,
                    ([r[k] for k in headers] for r in values),
                )
                path.unlink()
            if day == 3:
                values, _ = rows(path)
                values[0]["vendor_wire"] = str(number(values[0]["vendor_wire"]) - 100)
                headers = list(values[0])
                write_csv(path, headers, ([r[k] for k in headers] for r in values))

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "short-payment"
            self.assertEqual(control(run, revise)["score"], 99.8)
            report = grade(run)
            missed = [r for r in report["checks"] if abs(r["score"] - r["max"]) > 1e-9]
            self.assertEqual([c["field"] for c in missed], ["vendor_wire"])
            self.assertEqual(
                [d["delta"] for d in missed[0]["details"] if d["fraction"] == 0],
                ["100.00"],
            )
