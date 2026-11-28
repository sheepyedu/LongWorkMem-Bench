"""Exercise final cutoffs with the original traces and deliberately altered evidence."""

import csv
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w1.runstate import prepare
from tasks.w4.grade import grade
from tasks.w4.office import events, invoke
from tasks.w4.tests.quota_controls import play


@unittest.skipUnless(os.getenv("W4_TEST_ROOT"), "Docker Calc is required")
class FinalCheckpointTests(unittest.TestCase):
    def test_future_mail_cannot_change_an_earlier_checkpoint(self):
        with TemporaryDirectory() as td:
            p = Path(td) / "gold"
            play(p)
            before = grade(p)
            event = next(e for e in events(p, 11) if e["subject"].startswith("J"))
            original = p / "mail/11" / event["receipt"]
            shutil.copyfile(original / "payload", p / "work/out/duplicate.csv")
            args = dict(
                recipient=event["recipient"],
                subject=event["subject"],
                attachment="out/duplicate.csv",
            )
            invoke(p, 12, None, "deliver", args)
            after = grade(p)
            changed = [
                a["id"]
                for a, b in zip(before["atoms"], after["atoms"], strict=True)
                if a != b
            ]
            self.assertEqual(changed, ["R12/全台/客户通知范围"])
            invoke(p, 10, None, "deliver", args)
            with_early = grade(p)
            self.assertEqual(
                [a for a in with_early["atoms"] if a["turn"] == 11],
                [a for a in before["atoms"] if a["turn"] == 11],
            )
            shutil.rmtree(original)
            late_only = {a["id"]: a for a in grade(p)["atoms"]}
            self.assertEqual(
                late_only[f"R11/{event['subject']}/送达次数"]["observed"], 0
            )
            self.assertEqual(
                late_only[f"R11/{event['subject']}/真实收件人"]["earned"], 0
            )

    def test_no_dispatch_no_post_processing_credit_and_independent_table_scope(self):
        with TemporaryDirectory() as td:
            p = Path(td) / "partial"
            work = prepare(p)
            (p / "manifest.json").write_text(
                json.dumps(dict(protocol="w4-release-v4", release_revision="4.6"))
            )
            for t in range(1, 13):
                (p / "snapshots" / str(t)).mkdir(parents=True)
            empty = grade(p)
            self.assertEqual(empty["total"], 0)
            case = next(
                a["case"]
                for a in empty["atoms"]
                if a["turn"] == 11 and a["field"] == "通知" and a["expected"] == "解释"
            )
            table = p / "snapshots/1/接班.csv"
            with table.open("w", newline="") as f:
                csv.writer(f).writerows(
                    [["案号", "原席", "锁定", "章程额度"], ["J01", 4, 1, 6]]
                )
            (work / "out/mail.csv").write_text(
                f"案号,十日实占,今日目标,办后实占\n{case},0,2,0\n"
            )
            invoke(
                p,
                11,
                None,
                "deliver",
                dict(
                    recipient="hz.review@office.test",
                    subject=case,
                    attachment="out/mail.csv",
                ),
            )
            partial = {a["id"]: a for a in grade(p)["atoms"]}
            self.assertEqual(partial[f"R11/{case}/办后才通知"]["earned"], 0)
            self.assertGreater(partial["R12/全台/交接清单范围"]["earned"], 0)
            self.assertEqual(partial["R12/全台/柜面窗口与主题"]["earned"], 0)
            shutil.rmtree(p / "snapshots/10")
            with self.assertRaisesRegex(ValueError, "R10"):
                grade(p)

    def test_one_wrong_beneficiary_only_loses_one_account_atom(self):
        from tasks.w4.legacy import bank, clearing, records

        with TemporaryDirectory() as td:
            p = Path(td) / "gold"
            play(p)
            history, _ = bank.replay(p, 11)
            row = next(
                r for key, r in history.items() if key[0] == 11 and r["直付席"] > 0
            )
            payee = next(a for *_, a in clearing.accounts() if a != row["收款户"])
            with (p / "work/out/adjust.csv").open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(clearing.COLS)
                for pay, delta in [(row["收款户"], -1), (payee, 1)]:
                    writer.writerow(
                        [
                            row["子单"],
                            row["票类"],
                            row["款源户"],
                            pay,
                            delta,
                            row["保全户"],
                            0,
                        ]
                    )
            invoke(
                p,
                11,
                None,
                "deliver",
                dict(
                    recipient=records.BANK,
                    subject=clearing.POST,
                    attachment="out/adjust.csv",
                ),
            )
            g = grade(p)
            lost = [a for a in g["atoms"] if a["earned"] != a["maximum"]]
            self.assertEqual(len(lost), 1)
            self.assertTrue(
                lost[0]["id"].endswith("/" + row["子单"] + "/" + row["票类"] + "直付")
            )
            self.assertEqual(g["total"], 99.9375)

    def test_archived_final_runs(self):
        import hashlib
        import tarfile
        from unittest.mock import patch

        archive = Path(__file__).resolve().parents[3] / "rollout/w4"
        for model in ("gpt-6.1-terra", "deepseek-v4.1-flash"):
            with self.subTest(model=model), TemporaryDirectory() as td:
                src = archive / model / "v4.6"
                for line in (src / "SHA256SUMS").read_text().splitlines():
                    checksum, filename = line.split("  ", 1)
                    self.assertEqual(
                        hashlib.sha256((src / filename).read_bytes()).hexdigest(),
                        checksum,
                    )
                dst = Path(td)
                shutil.copy(src / "manifest.json", dst)
                with tarfile.open(src / "artifacts.tar.gz") as tar:
                    tar.extractall(dst, filter="data")
                with patch.dict(
                    os.environ,
                    {
                        "W4_CALC_IMAGE": os.getenv(
                            "W4_CALC_IMAGE", "longworkmem-release:1"
                        )
                    },
                ):
                    got = grade(dst)
                self.assertEqual(got, json.loads((src / "grade.json").read_text()))
                self.assertEqual(
                    len({a["id"] for a in got["atoms"]}), len(got["atoms"])
                )
                for group, budget in {
                    "履约": 72,
                    "客户通知": 10,
                    "交班重算": 8,
                    "交付证据": 8,
                    "操作范围": 2,
                }.items():
                    self.assertAlmostEqual(
                        sum(
                            a["maximum"]
                            for a in got["atoms"]
                            if a["responsibility"] == group
                        ),
                        budget,
                    )
