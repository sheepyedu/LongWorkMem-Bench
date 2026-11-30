import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tasks.w1.mail import act
from tasks.w1.office import IMAGE
from tasks.w5.case import ACCOUNTS, DAYS, portfolio
from tasks.w5.desk import filing, mail, payments
from tasks.w5.grade import score, replay
from tasks.w5.inventory import measure
from tasks.w5.materials import table
from tasks.w5.reference import play
from tasks.w5.run import advance, seal, start, verify
from tasks.w5.workbook import probe

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "docs/results/w5"


class QuarterCloseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory(dir=os.getenv("W5_TEST_ROOT"))
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.gold = cls.root / "reference"
        play(cls.gold)
        cls.docker = bool(os.getenv("W5_TEST_DOCKER"))
        cls.probes = probe(cls.gold, IMAGE) if cls.docker else {}
        cls.good = score(cls.gold, cls.probes)

    def test_reference_and_fingerprint(self):
        self.assertEqual(
            measure(), json.loads((RESULTS / "materials.json").read_text())
        )
        self.assertEqual(self.good["score"], 100 if self.docker else 90)
        self.assertEqual(sum(r["maximum"] for r in self.good["atoms"]), 100)
        self.assertEqual(verify(self.gold)["status"], "complete")
        self.assertFalse((self.gold / "work/input/Loan").exists())
        self.assertEqual(
            [
                p["posted"]
                for p in sorted(payments(self.gold), key=lambda p: p["posted"])
            ],
            [400, 900, 3000, 5400],
        )
        self.assertEqual(len(mail(self.gold, 8)), 4)
        if self.docker:
            self.assertEqual(self.good, replay(self.gold))

    def test_blank_shift_and_frozen_evidence_integrity(self):
        run = self.root / "blank"
        meta = start(run, "control", IMAGE)
        for t in DAYS:
            advance(run, t)
            seal(run, meta, t, 0)
        self.assertEqual(replay(run)["score"], 0)
        (run / "snapshots/2/identity.csv").write_text("folio,deed,relation\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            replay(run)

    def test_own_wrong_filing_can_be_traced_and_repaired(self):
        run = self.root / "incorrect-filing"
        play(run, missed_first=True)
        result = score(run, self.probes)
        self.assertAlmostEqual(self.good["score"] - result["score"], 2.5)
        failed = [
            r
            for r in result["atoms"]
            if r["earned"] == 0
            and r["group"] not in ("planning model", "portfolio total")
        ]
        self.assertEqual(
            [(r["group"], r["case"]) for r in failed], [("close", ACCOUNTS[0].folio)]
        )
        self.assertEqual(len(mail(run, 8)), 5)
        ref, actual = filing(run, 4)
        _, adjusted = filing(run, 7)
        self.assertEqual(actual[ACCOUNTS[0].folio]["arr"], "1201200")
        self.assertEqual(adjusted[ACCOUNTS[0].folio]["original_receipt"], ref)

    def test_one_earlier_deed_changes_one_later_customer(self):
        run = self.root / "alternate"
        play(run, change_early_deed=True)
        for t, field in ((4, "arr"), (7, "restated")):
            _, orig = filing(self.gold, t)
            _, alt = filing(run, t)
            changed = {
                k: int(alt[k][field]) - int(row[field])
                for k, row in orig.items()
                if alt[k][field] != row[field]
            }
            self.assertEqual(changed, {ACCOUNTS[0].folio: 1200000})
        for t in (2, 3, 4, 6, 8):
            for path in (run / "work/inbox" / f"shift-{t:02}").glob("*"):
                # Real vault receipts describe the different run and are intentionally unique.
                if path.name != "Vault intake receipt.csv":
                    self.assertEqual(
                        path.read_bytes(),
                        (self.gold / path.relative_to(run)).read_bytes(),
                    )

    def test_extra_notice_and_wrong_payment_are_distinct_failures(self):
        run = self.root / "wrong-customer"
        shutil.copytree(self.gold, run)
        a = ACCOUNTS[2]
        receipt, restated = filing(run, 7)
        row = restated[a.folio]
        table(
            run / "work/out/old-agent.csv",
            "folio,restatement_receipt,delta,restated",
            [(a.folio, receipt, row["delta"], row["restated"])],
        )
        act(run, 8, "deliver", a.contact, "out/old-agent.csv", "SEPTEMBER CORRECTION")
        # The earlier correct delivery remains in the journal.
        loss = self.good["score"] - score(run, self.probes)["score"]
        self.assertAlmostEqual(loss, 5 / 8)
        for ev, data in mail(run, 6):
            if data[0]["folio"] == a.folio:
                file = run / "mail/6" / ev["receipt"] / "payload"
                file.write_text(
                    file.read_text().replace(
                        a.ref("TRUST-REMITTANCE"), ACCOUNTS[3].ref("TRUST-REMITTANCE")
                    )
                )
        wrong = score(run, self.probes)
        self.assertAlmostEqual(self.good["score"] - wrong["score"], (5 + 12) / 8)
        self.assertEqual(sum(p["posted"] for p in payments(run)), 9700)

    def test_quantity_change_crosses_customer_boundary(self):
        seats = [a.units for a in ACCOUNTS]
        before = portfolio(seats, True)
        seats[5] = 48
        after = portfolio(seats, True)
        self.assertEqual(after[4] - before[4], -16800)
        self.assertEqual(before[:4] + before[6:], after[:4] + after[6:])

    def test_preview_entrypoint_and_mail_tool(self):
        path = self.root / "preview"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "tasks.w5.run",
                "preview",
                str(path),
                "--edition",
                "legacy",
                "--through",
                "2",
            ],
            check=True,
            capture_output=True,
        )
        self.assertTrue((path / "work/input/Loan").is_dir())
        self.assertFalse((path / "work/inbox/shift-06").exists())
        if self.docker:
            request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "shell",
                    "arguments": {
                        "command": "test ! -e ../manifest.json && test ! -w input && test -w notes && wc -l 'input/CRM/September portfolio.csv'"
                    },
                },
            }
            call = subprocess.run(
                [sys.executable, "-m", "tasks.w1.office", str(path), "2", "docker"],
                input=json.dumps(request) + "\n",
                text=True,
                capture_output=True,
                check=True,
            )
            payload = json.loads(
                json.loads(call.stdout)["result"]["content"][0]["text"]
            )
            self.assertEqual(payload["status"], 0)
            self.assertIn("9 input/CRM/", payload["output"])

    def test_archived_delivery_replays_with_its_original_receipts(self):
        import tarfile

        run = self.root / "frozen"
        with tarfile.open(RESULTS / "reference.tar.xz") as archive:
            archive.extractall(run, filter="data")
        self.assertEqual(verify(run)["mode"], "reference")
        if self.docker:
            graded = replay(run)
            self.assertEqual(graded["score"], 100)
            self.assertEqual(
                graded["diagnostics"]["selective update after correct close"],
                {"eligible": 4, "correct": 4},
            )

    @unittest.skipUnless(os.getenv("W5_TEST_DOCKER"), "requires sandboxed Calc")
    def test_frozen_values_do_not_pass_the_model_probe(self):
        from openpyxl import load_workbook

        run = self.root / "literal"
        shutil.copytree(self.gold, run)
        file = run / "snapshots/8/handover.xlsx"
        book = load_workbook(file)
        for i, row in enumerate(self.probes["as delivered"], 2):
            book["Planning"].cell(i, 3, row[2])
        book.save(file)
        book.close()
        static = score(run, probe(run, IMAGE))
        self.assertLess(static["score"], 100)
        self.assertEqual(static["groups"]["close"], 20)
        failures = [a for a in static["atoms"] if a["earned"] == 0]
        self.assertTrue(
            any(
                a["case"] == ACCOUNTS[4].folio + "/one yard releases both rights"
                for a in failures
            )
        )
