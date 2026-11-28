import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.w1.runstate import prepare
from tasks.w4.office import invoke
from tasks.w4.legacy.files import submitted
from tasks.w4.legacy import records


class LegacyTests(unittest.TestCase):
    def test_rights_balance_is_time_scoped_and_amendable(self):
        with TemporaryDirectory() as td:
            run = Path(td) / "r"
            work = prepare(run)
            (run / "manifest.json").write_text(
                json.dumps({"protocol": "w4-release-v4", "release_revision": "4.5"})
            )
            child = next(records.children())[0]

            def post(day, n):
                (work / "out/m.csv").write_text(f"子单,旧约席,承继席\n{child},{n},0\n")
                return invoke(
                    run,
                    day,
                    None,
                    "deliver",
                    dict(
                        subject=records.SUBJECT,
                        recipient=records.BANK,
                        attachment="out/m.csv",
                    ),
                )["receipt"]

            def get(day, cut="", receipt=""):
                return invoke(
                    run,
                    day,
                    None,
                    "receipt_query",
                    dict(case="权益", as_of=cut, receipt=receipt),
                )

            post(9, 1)
            post(9, 2)
            ack = post(10, 3)
            self.assertEqual(get(10, "9")["行"], [[child, 2, 0]])
            self.assertEqual(get(10)["行"], [[child, 3, 0]])
            self.assertEqual(get(10, receipt=ack)["行"][0][-1], "受理")
            self.assertEqual(get(11)["行"], [])

    def test_alias_uses_unique_evidence_and_declared_precedence(self):
        with TemporaryDirectory() as td:
            d = Path(td)
            c = ("今日目标", "通知")
            alt = d / "异议表.csv"
            alt.write_text("案号,通知,今日目标\nJ01,无,0\n")
            self.assertEqual(submitted(d, "异议.csv", c), alt)
            (d / "草稿.csv").write_text("案号,通知,今日目标\nJ01,解释,8\n")
            self.assertFalse(submitted(d, "异议.csv", c).is_file())
            canonical = d / "异议.csv"
            canonical.write_text(alt.read_text())
            self.assertEqual(submitted(d, "异议.csv", c), canonical)
