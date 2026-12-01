import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook
from tasks.w8.forecast import reprice, expert_workbook
from tasks.w8.grade import score, verify
from tasks.w8.validation import replay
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
        cls.anchors = json.loads((cls.root / "calibration.json").read_text())["anchors"]
        cls.expert = cls.root / "reference_expert"

    def test_all_six_groups_every_checkpoint_and_replay(self):
        g = json.loads((self.expert / "grade.json").read_text())
        b = json.loads((self.root / "blank/grade.json").read_text())
        self.assertEqual(g["total"], 100)
        self.assertEqual(b["total"], 0)
        self.assertEqual(len(g["checks"]), len(set(i["item"] for i in g["checks"])))
        self.assertGreater(len(g["checks"]), 390)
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

    def test_equivalent_and_malformed_frozen_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            shutil.copytree(self.expert / "snapshots", run / "snapshots")
            shutil.copy(self.expert / "manifest.json", run)
            out = run / "snapshots/14/out"
            path = out / "close_bridge.json"
            payload = json.loads(path.read_text())

            def rehash():
                from tasks.w8.validation import digest_file

                p = run / "manifest.json"
                m = json.loads(p.read_text())
                m["turns"][-1]["outputs"] = {
                    k.name: digest_file(k) for k in out.iterdir()
                }
                save(p, m)

            vals = [(True, None, "preverified")] * 128
            for e in payload["entries"]:
                for item in (e["then_lawful"], e["actual_filed"]):
                    c = item["tariff_code"]
                    item["tariff_code"] = c[:4] + "." + c[4:6] + "." + c[6:]
                    item["origin"] = {"A": "Arden", "B": "Bellport", "Z": "Zennor"}[
                        item["origin"]
                    ]
                    item["duty_usd"] = f"${float(item['duty_usd']):,.2f}"
            path.unlink()
            path = out / "Signed handover.JSON"
            save(path, payload)
            rehash()
            self.assertEqual(
                score(run, self.anchors, self.image, calc=vals)["total"], 100
            )
            payload["entries"][0]["actual_filed"]["receipt"] = {"unreadable": True}
            save(path, payload)
            rehash()
            partial = score(run, self.anchors, self.image, calc=vals)
            self.assertGreater(partial["total"], 95)
            self.assertLess(partial["total"], 100)
            path.write_text("null")
            rehash()
            partial = score(run, self.anchors, self.image, calc=vals)
            self.assertAlmostEqual(partial["total"], 96, places=4)

    def test_cash_outcomes_and_historical_truth_are_separate(self):
        raw = json.loads((self.root / "strong_no_retro/grade.json").read_text())
        actual = [
            x
            for x in raw["checks"]
            if x["item"].startswith("bridge.") and x["item"].endswith(".actual")
        ]
        self.assertEqual(len(actual), 60)
        self.assertTrue(all(abs(x["max"] - x["points"]) < 1e-7 for x in actual))
        self.assertLess(raw["groups"]["finance"], 26)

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
