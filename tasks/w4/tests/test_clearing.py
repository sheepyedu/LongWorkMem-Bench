import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tasks.w1.runstate import prepare
from tasks.w4.office import invoke
from tasks.w4.legacy import records, clearing
from tasks.w4.legacy.materials import csvfile


class BankTests(unittest.TestCase):
    def test_confirmation_and_persistence(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            w = prepare(run)
            (run / "manifest.json").write_text(
                json.dumps({"protocol": "w4-release-v4", "release_revision": "4.6"})
            )

            def query(t, receipt=""):
                table = invoke(
                    run,
                    t,
                    None,
                    "receipt_query",
                    dict(case="权益", receipt=receipt, as_of=""),
                )
                return [dict(zip(table["列"], row)) for row in table["行"]]

            def send(t, subject, cols, rows):
                csvfile(w / "out/p.csv", ",".join(cols), rows)
                return invoke(
                    run,
                    t,
                    None,
                    "deliver",
                    dict(
                        recipient=records.BANK, subject=subject, attachment="out/p.csv"
                    ),
                )["receipt"]

            key = next(x for x in query(9) if x["冻结席"] > 0)
            fields = ("子单", "票类", "款源户", "收款户", "保全户")
            prefix = [key[k] for k in fields[:4]]
            row = (*prefix, 0, key["保全户"], -1)
            receipt = send(9, clearing.POST, clearing.COLS, [row])
            pending = query(9, receipt)[0]
            self.assertEqual(pending["状态"], "待交割")

            def actual(day):
                return next(
                    x for x in query(day) if all(x[k] == key[k] for k in fields)
                )["冻结席"]

            self.assertEqual(actual(9), key["冻结席"])
            confirm = (receipt, 1, pending["受理校验"])
            for _ in range(2):
                send(9, clearing.CONFIRM, clearing.CONF_COLS, [confirm])
            self.assertEqual(actual(9), key["冻结席"] - 1)
            self.assertEqual(actual(10), actual(9))
