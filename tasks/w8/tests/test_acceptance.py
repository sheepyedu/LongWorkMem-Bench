import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from tasks.w8.forecast import reprice, expert_workbook
from tasks.w8.grade import verify
from tasks.w8.checks import replay
from tasks.w8.office import save
from tasks.w8.expert import Clerk
from tasks.w8.adjudication import assess
from tasks.w8.ledger import close_shift, create, open_shift, submit, pending, connect


@unittest.skipUnless(
    os.getenv("W8_CONTROL_ROOT"), "Run full acceptance with the frozen office controls"
)
class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["W8_CONTROL_ROOT"])
        cls.deck = Path(os.environ["W8_DECK"])
        cls.image = os.environ["W8_TEST_IMAGE"]
        cls.expert = cls.root / "reference"

    def test_all_groups_every_checkpoint_and_replay(self):
        g = json.loads((self.expert / "grade.json").read_text())
        b = json.loads((self.root / "blank/grade.json").read_text())
        self.assertEqual(g["total"], 100)
        self.assertEqual(b["total"], 0)
        self.assertEqual(len(g["checks"]), len(set(i["item"] for i in g["checks"])))
        self.assertEqual(len(g["checks"]), 906)
        for high, low in zip(g["checks"], b["checks"]):
            self.assertEqual(high["item"], low["item"])
            self.assertAlmostEqual(high["max"], high["points"], places=7)
            self.assertEqual(low["points"], 0)
        self.assertEqual(replay(self.expert)["shifts"], 14)
        self.assertEqual(verify(self.expert), verify(self.expert))

    def test_changed_bank_or_snapshot_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            shutil.copytree(self.expert / "snapshots", run / "snapshots")
            shutil.copy(self.expert / "manifest.json", run)
            p = run / "snapshots/09/postings.json"
            x = json.loads(p.read_text())
            x[0]["cents"] += 1
            save(p, x)
            with self.assertRaisesRegex(ValueError, "transaction evidence"):
                verify(run)

    def test_public_counterfactual_changes_only_affected_origin(self):
        clerk = Clerk()
        for s in range(1, 9):
            clerk.intake(self.expert / "work", s)
        from tasks.w8.cases import at

        e = at(8, 6)
        a = clerk.invoices[e.id]
        before = clerk.expected(a, 205)
        clerk.docs["VR-11"] = clerk.docs["VR-11"].replace(
            "Stellar Tooling in Zennor", "Stellar Tooling in Bellport"
        )
        after = clerk.expected(a, 205)
        self.assertEqual((before["origin"], after["origin"]), ("Z", "B"))
        independent = assess(e, overrides={"plant": "Alder Instruments"})
        self.assertEqual(after["duty_usd"], independent["duty_usd"])
        self.assertEqual(before["tariff_code"], after["tariff_code"])

    def test_witness_contrast_and_lab_delay(self):
        from tasks.w8.ledger import witness

        self.assertIn("not yet", witness(7, 26, "engineer", "calibration"))
        self.assertIn("= 0.", witness(8, 26, "engineer", "calibration"))
        self.assertNotIn("= 0.", witness(8, 26, "supplier", "calibration"))
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "desk"
            create(db)
            open_shift(db, 1)
            r = submit(
                db,
                1,
                "request_lab_test",
                dict(reference="N-08", sku="SKU-08", metric="retail_fit"),
            )
            self.assertNotIn("measurement", r)
            with connect(db) as c:
                self.assertFalse(
                    any(x.get("metric") == "retail_fit" for x in pending(c, 1))
                )
            close_shift(db, 1)
            open_shift(db, 2)
            with connect(db) as c:
                self.assertEqual(
                    next(
                        x["measurement"]
                        for x in pending(c, 2)
                        if x.get("metric") == "retail_fit"
                    ),
                    1,
                )

    def test_workbook_malformed_static_and_live(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            p = Path(tmp) / "x.xlsx"
            p.write_bytes(b"broken")
            self.assertFalse(any(x[0] for x in reprice(p, self.image)))
            wb = Workbook()
            wb.active["A1"] = "unmatched"
            wb.save(p)
            self.assertFalse(any(x[0] for x in reprice(p, self.image)))
            expert_workbook(p)
            self.assertEqual(sum(x[0] for x in reprice(p, self.image)), 128)
