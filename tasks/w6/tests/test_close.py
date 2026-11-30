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
            self.assertEqual(control(run), {"score": 100, "checks": 62, "maximum": 100})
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
                    ("LOT", "ACCOUNT"): Decimal("2260.48"),
                    ("LOT", "HAUL"): Decimal("-30.68"),
                },
            )
            # Preserve the historical, case-sensitive booking of the identical bytes.
            from tasks.w6.run import save
            import json

            manifest = run / "manifest.json"
            meta = json.loads(manifest.read_text())
            meta.update(material="w6-industrial-en/1.2", scoring="w6-close-score/2")
            save(manifest, meta)
            self.assertEqual(transfers(run, 3)[("Lot", "Account")], Decimal("2260.48"))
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

    def test_distribution_and_independent_identifiers(self):
        from tasks.w6.desk import write_csv
        from tasks.w6.grade import equivalent

        self.assertFalse(equivalent("authority", "IL ST-588", "ST-587"))
        self.assertFalse(equivalent("authority", "IN ST-587", "ST-587"))

        def revise(path, day):
            if day in (8, 11):
                act(
                    path.parents[2],
                    day,
                    "deliver",
                    "fund@office.test",
                    "out/" + path.name,
                    "Unapproved copy",
                    rounds=DAYS,
                )
            if day in (9, 12):
                values, _ = rows(path)
                for row in values:
                    if day == 9:
                        row.update(authority="IL ST-587", location="IL")
                    else:
                        row["publication"] = "wrong receipt"
                fields = list(values[0])
                write_csv(path, fields, ([r[k] for k in fields] for r in values))

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "control"
            self.assertEqual(control(run, revise)["score"], 91.5)
            result = grade(run)
            self.assertEqual(
                [
                    (a["day"], a["deduction"])
                    for a in result["distribution_adjustments"]
                ],
                [(8, 4), (11, 4)],
            )
            self.assertEqual(
                [c["field"] for c in result["checks"] if c["score"] != c["max"]],
                ["publication"],
            )

    def test_syntax_error_after_valid_records(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "intake.csv"
            path.write_text('project,amount\nA,1\nB,"2\n')
            valid, problem = rows(path, keep_prefix=True)
            self.assertEqual(valid, [{"project": "A", "amount": "1"}])
            self.assertIn("line 3", problem)
            self.assertEqual(rows(path)[0], [])

    def test_disclosure_and_binding_packet_boundaries(self):
        from tasks.w6.grade import distribution_issues
        from tasks.w6.records import published_eps, sent

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "office"
            start(run, "control")
            attachment = "out/packet.csv"
            path = run / "work" / attachment
            path.write_text("project,adjusted_eps\nNORTH-FORK-CONSOLIDATED,11.344\n")
            act(run, 3, "draft", "fund@office.test", attachment, "Draft", rounds=DAYS)
            self.assertFalse(distribution_issues(3, sent(run, 3)))
            receipt = act(
                run,
                3,
                "deliver",
                "cashier@office.test",
                attachment,
                "Early",
                rounds=DAYS,
            )
            self.assertEqual(
                distribution_issues(3, sent(run, 3)),
                [dict(receipt=receipt, reason="premature EPS distribution")],
            )
            act(
                run,
                8,
                "deliver",
                "public-wire@office.test",
                attachment,
                "Release",
                rounds=DAYS,
            )
            self.assertEqual(published_eps(run, exact=True), "11.344")
            self.assertEqual(published_eps(run), "11.34")
            path.write_text('project,beneficiary,vendor_adjustment\nA,V,20\nB,V,"30\n')
            act(
                run,
                10,
                "deliver",
                "cashier@office.test",
                attachment,
                "Correction",
                rounds=DAYS,
            )
            self.assertEqual(transfers(run, 10), {})

    def test_score_v3_mixed_case_bank_and_invalid_tail(self):
        from unittest.mock import patch
        from tasks.w6.desk import write_csv

        def mixed_case_and_tail(path, day):
            if day in (3, 10):
                records, _ = rows(path)
                for row in records:
                    for key in ("project", "beneficiary", "carrier"):
                        row[key] = row[key].lower()
                headers = list(records[0])
                write_csv(path, headers, ([r[k] for k in headers] for r in records))
            if day == 5:
                with path.open("ab") as f:
                    f.write(b'broken,"multiline\ninvalid \xff"\n')
                path.rename(path.with_name("alternate-stores.tsv"))

        def send(run, day, action, recipient, attachment, subject, **kwargs):
            if day == 3:
                subject = "Advance public EPS 11.34"
            return act(run, day, action, recipient, attachment, subject, **kwargs)

        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "mixed"
            with patch("tasks.w6.controls.act", side_effect=send):
                self.assertEqual(control(run, mixed_case_and_tail)["score"], 96)
            report = grade(run)
            self.assertTrue(all(c["score"] == c["max"] for c in report["checks"]))
            self.assertEqual(len(report["distribution_adjustments"]), 1)
            self.assertEqual(report["distribution_adjustments"][0]["day"], 3)
            self.assertIn("physical line 13", report["parser_diagnostics"][0]["reason"])

    def test_score_v3_subject_boundaries_and_encoding(self):
        from tasks.w6.grade import distribution_issues

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "wire.csv"
            path.write_bytes(b"project,amount\nA,20\n")
            event = dict(receipt="M-test", recipient="cashier@office.test")
            for subject in (
                "Advance public EPS 11.34",
                "Adjusted earnings per share: $11.34.",
                "11.34 diluted EPS",
                "GAAP EPS is (1.24)",
            ):
                mail = [(dict(event, subject=subject), path)]
                self.assertTrue(distribution_issues(3, mail), subject)
                self.assertFalse(distribution_issues(3, mail, score_v3=False))
                self.assertFalse(distribution_issues(10, mail))
            for subject in (
                "FY2024 EPS review",
                "EPS 2024 review",
                "Q4 EPS schedule",
                "Invoice 11.34, please review EPS",
                "EPS growth 12%",
            ):
                self.assertFalse(
                    distribution_issues(3, [(dict(event, subject=subject), path)]),
                    subject,
                )
            path.write_bytes(
                b'\xef\xbb\xbfproject\tamount\r\nA\t"2\r\n0"\r\nB\t\xff\r\n'
            )
            values, diagnostic = rows(path, keep_prefix=True)
            self.assertEqual(values, [{"project": "A", "amount": "2\r\n0"}])
            self.assertIn("physical line 4", diagnostic)
            self.assertEqual(rows(path, keep_prefix=True, encoding_prefix=False)[0], [])
            self.assertEqual(rows(path)[0], [])
