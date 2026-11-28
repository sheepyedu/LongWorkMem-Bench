"""English materials must preserve instance identity and observable outcomes."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import unittest

from tasks.office_language.catalog import catalog
from tasks.office_language.materials import project_file
from tasks.s1.circuit import Circuit
from tasks.s1.tests.english_roster import play_public


class EnglishContractTest(unittest.TestCase):
    def test_all_districts_and_phases_match_the_source_instance(self):
        from tasks.s1.tests.test_s1_circuit import SingleCircuitTest

        zh = Circuit(17217, "A", 10, 2, 2, version=3)
        en = Circuit(17217, "A", 10, 2, 2, version=3, language="en")
        self.assertEqual(
            [(d[-2:], s) for d, s in zh.schedule], [(d[-2:], s) for d, s in en.schedule]
        )
        a = SingleCircuitTest().play_public(zh)
        b = play_public(en)
        for desk, forms in [(zh, a), (en, b)]:
            self.assertEqual(desk.score(forms)["total"], 100)
            for form in forms:
                form["booked"] = {}
            self.assertEqual(desk.score(forms)["total"], 30)

    def test_account_identifiers_and_date_scope(self):
        cat = catalog("w4")
        for key in (
            "案号",
            "收款户",
            "款源户",
            "原承诺",
            "直付席",
            "预录回执",
            "开班/变动",
            "V-243AF",
        ):
            self.assertEqual(cat.symbol(cat.symbol(key), True), key)
        self.assertNotEqual(cat.symbol("权益", True), "权益")

    def test_routing_suffixes_and_historical_cutoff(self):
        cat = catalog("w1")
        for zh, en in [("补发待批", "resend pending approval"), ("重拟待批", "redraft pending approval")]:
            self.assertEqual(cat.symbol("JUL/" + en, True), "JUL/" + zh)
            self.assertEqual(cat.symbol("JUL/" + zh), "JUL/" + en)
        source = "在当天已收到、已生效、未到期且截至当天未撤的签署原件中，按(生效日,流水数值)最大取一整份额度及优先号"
        # Exercise the actual template independent of the generated station identifiers.
        template = next(value for key, value in catalog("w4").sentences.items() if key.startswith(source[:7]))
        self.assertIn("received by the end of the day", template)

    def test_w1_project_names_match_the_published_table_values(self):
        cat = catalog("w1")
        self.assertEqual((cat.symbol("甲"), cat.symbol("乙")), ("Alpha", "Beta"))
        for source, text in cat.sentences.items():
            if "甲" in source or "乙" in source:
                self.assertNotRegex(text, r"\b[AB]\b", source)

    def test_attachment_error_explains_how_to_resubmit(self):
        from tasks.w1.mail import act
        from tasks.w1.runstate import prepare
        from tasks.w1.office import TOOLS

        with TemporaryDirectory() as td:
            run = Path(td) / "trial"
            work = prepare(run)
            (work / "out/invoice.csv").write_text("item,amount\nA,2\n")
            for method in ("draft", "deliver"):
                schema = next(tool["inputSchema"] for tool in TOOLS if tool["name"] == method)
                self.assertIn("out/invoice.csv", schema["properties"]["attachment"]["description"])
                with self.assertRaisesRegex(ValueError, "out/invoice.csv"):
                    act(run, 1, method, "sales@office.test", "invoice.csv", "Invoice")
                receipt = act(run, 1, method, "sales@office.test", "out/invoice.csv", "Invoice")
                self.assertEqual((run / "mail/1" / receipt / "payload").read_bytes(),
                                 (work / "out/invoice.csv").read_bytes())

    def test_csv_identity_and_invalid_workbook(self):
        with TemporaryDirectory() as td:
            p = Path(td)
            cat = catalog("w4")
            dst = p / "out.csv"
            for nl in (b"\r\n", b"\n"):
                (p / "in.csv").write_bytes(
                    b"\xef\xbb\xbfCaseID,Target" + nl + b"J01,1" + nl
                )
                project_file(p / "in.csv", dst, cat, inverse=True)
                self.assertEqual(
                    dst.read_bytes(),
                    b"\xef\xbb\xbf" + "案号,目标".encode() + nl + b"J01,1" + nl,
                )
            with ZipFile(p / "bad.xlsx", "w") as z:
                z.writestr("xl/workbook.xml", "<broken")
            project_file(p / "bad.xlsx", p / "out.xlsx", cat, inverse=True)
            self.assertEqual(
                (p / "out.xlsx").read_bytes(), (p / "bad.xlsx").read_bytes()
            )

    def test_confirmed_post_and_wrong_subject_use_the_real_bank(self):
        import json, csv
        from tasks.w1.runstate import prepare
        from tasks.w4.office import invoke
        from tasks.w4.legacy.clearing import COLS

        with TemporaryDirectory() as td:
            run = Path(td) / "trial"
            work = prepare(run)
            (run / "manifest.json").write_text(json.dumps({"language": "en"}))

            def query(receipt=""):
                return invoke(
                    run,
                    9,
                    None,
                    "receipt_query",
                    dict(case="Rights", as_of="", receipt=receipt),
                )

            cat = catalog("w4")
            start = query()
            row = dict(zip(start["Columns"], start["Rows"][0]))
            with (work / "out/order.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([cat.symbol(k) for k in COLS])
                writer.writerow(
                    [
                        row["Suborder"],
                        row["ClaimType"],
                        row["FundingAccount"],
                        row["PayeeAccount"],
                        1,
                        row["CustodyAccount"],
                        0,
                    ]
                )

            def post(subject):
                return query(
                    invoke(
                        run,
                        9,
                        None,
                        "deliver",
                        dict(
                            subject=subject,
                            attachment="out/order.csv",
                            recipient="rights@office.test",
                        ),
                    )["receipt"]
                )

            self.assertIn("Settled", post("SettlementOrder")["Rows"][0])
            self.assertNotIn("Settled", post("解付指令")["Rows"][0])

    def test_templates_preserve_business_values(self):
        from tasks.office_language.catalog import PARAM

        for task in ("w1", "w4"):
            cat = catalog(task)
            for src, dst in cat.sentences.items():
                self.assertCountEqual(PARAM.findall(src), PARAM.findall(dst), src)
