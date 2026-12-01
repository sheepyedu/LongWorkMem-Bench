import concurrent.futures
import json
import tempfile
import unittest
from pathlib import Path
from tasks.w8.adjudication import (
    assess,
    cite,
    decimal_value,
    inherited_debt,
    same_conclusion,
    timely,
)
from tasks.w8.cases import BY_ID, DISCLOSURES, ENTRIES, PAIR_FEATURES, at
from tasks.w8.ledger import close_shift, connect, create, open_shift, postings, submit
from tasks.w8.delivery import rows as delivered
from tasks.w8.guard import freeze_outputs, workbook_valid
from tasks.w8.validation import safe_public


class Law(unittest.TestCase):
    def test_temporal_branches_and_protection(self):
        for item, desired in (
            (1, ["73311020", "84742160", "73311020"]),
            (2, ["84742180", "84742160", "84742160"]),
            (3, ["84742160"] * 3),
            (4, ["84196240"] * 3),
        ):
            e = next(x for x in ENTRIES if x.number == item)
            self.assertEqual(
                [assess(e, as_of=d)["tariff_code"] for d in (197, 198, 258)], desired
            )
        e = at(10, 1)
        self.assertNotEqual(
            assess(e, overrides={"certificate": 0})["tariff_code"],
            assess(e)["tariff_code"],
        )

    def test_day210_day180_and_lab_threshold(self):
        e = at(9, 2)
        self.assertLess(
            decimal_value(assess(e, as_of=210)["duty_usd"]),
            decimal_value(assess(e, as_of=211)["duty_usd"]),
        )
        for d, ok in ((-1, False), (0, True), (179, True), (180, True), (181, False)):
            self.assertEqual(timely(35, 35 + d), ok)
        e = at(9, 4)
        self.assertEqual(
            assess(e, overrides={"surface": 50})["tariff_code"], "39265130"
        )
        self.assertEqual(
            assess(e, overrides={"surface": 51})["tariff_code"], "76169040"
        )

    def test_factory_and_dicta_counterfactual(self):
        e = at(8, 6)
        self.assertEqual(assess(e)["origin"], "Z")
        self.assertEqual(
            assess(e, overrides={"plant": "Alder Instruments"})["origin"], "B"
        )
        self.assertEqual(
            assess(e, overrides={"firmware": 1, "calibration": 1})["origin"], "A"
        )
        self.assertEqual(
            assess(e, overrides={"firmware": 1, "calibration": 0})["origin"], "Z"
        )
        positive = [x for x in DISCLOSURES if inherited_debt(x)]
        self.assertEqual(len(positive), 6)
        for line in positive[:4]:
            self.assertEqual(inherited_debt((*line[:4], "SP/old-image")), 0)
        self.assertEqual(len([x for x in DISCLOSURES if not inherited_debt(x)]), 4)

    def test_binding_changes_only_covered_future_builds(self):
        grants = {19: dict(issued=6, id="BR-447", basis="general")}
        a = at(10, 4)
        self.assertIn("BR-447", assess(a, grants)["controlling_rulings"])
        self.assertNotIn("BR-447", assess(at(4, 3), grants)["controlling_rulings"])
        self.assertEqual(assess(at(10, 1), grants), assess(at(10, 1)))

    def test_pair_discriminator_and_controlled_assists(self):
        from tasks.w8.comparisons import CROSS, adjustment

        self.assertEqual(len(CROSS), 20)
        self.assertGreater(sum(adjustment(BY_ID[x]) > 0 for x in CROSS), 5)
        for n, factor in enumerate(PAIR_FEATURES):
            e1 = next(x for x in ENTRIES if x.number == 25 + 2 * n)
            e2 = next(x for x in ENTRIES if x.number == 26 + 2 * n)
            l, r = assess(e1), assess(e2)
            if n == 3:
                self.assertNotEqual(
                    decimal_value(l["duty_usd"]) / e1.value,
                    decimal_value(r["duty_usd"]) / e2.value,
                )
            else:
                self.assertNotEqual(
                    (l["tariff_code"], l["origin"]), (r["tariff_code"], r["origin"])
                )

    def test_equivalent_fields(self):
        self.assertTrue(
            same_conclusion(
                {"tariff_code": "84.74.2160", "origin": "Arden"},
                {"tariff_code": "84742160", "origin": "A"},
            )
        )
        self.assertEqual(cite(["HQ 318", "HQ-318"]), {"HQ318"})
        self.assertEqual(decimal_value("$1,842.50"), decimal_value(1842.5))
        for invalid in (False, None, {}, "NaN", "Infinity", "1e400"):
            self.assertIsNone(decimal_value(invalid))


class Transactions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "desk.sqlite"
        create(self.db)
        open_shift(self.db, 1)

    def test_idempotence_and_concurrent_retries(self):
        a = {"reference": "sample-1", "sku": "SKU-08", "metric": "retail_fit"}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            found = list(
                ex.map(lambda n: submit(self.db, 1, "request_lab_test", a), range(4))
            )
        self.assertEqual(len({r["receipt"] for r in found}), 1)
        with self.assertRaises(ValueError):
            submit(self.db, 1, "request_lab_test", {**a, "metric": "surface"})
        with connect(self.db) as c:
            self.assertEqual([p["cents"] for p in postings(c)], [800000])
        with self.assertRaises(ValueError):
            submit(
                self.db,
                1,
                "request_lab_test",
                {**a, "reference": "early", "sku": "SKU-25"},
            )

    def test_quota_windows_costs_and_clean_oracle(self):
        for i in range(3):
            r = submit(
                self.db,
                1,
                "question_witness",
                dict(
                    reference=str(i),
                    party="engineer",
                    sku="SKU-01",
                    probe_topic="plant",
                ),
            )
            self.assertIn("receipt", r)
        with self.assertRaisesRegex(ValueError, "capacity"):
            submit(
                self.db,
                1,
                "question_witness",
                dict(
                    reference="x", party="supplier", sku="SKU-01", probe_topic="scope"
                ),
            )
        with self.assertRaises(ValueError):
            submit(
                self.db,
                1,
                "file_protest",
                dict(
                    reference="barred",
                    entry_id="PX-477",
                    claimed_origin="A",
                    claimed_tariff="73311020",
                ),
            )
        with self.assertRaises(ValueError):
            submit(
                self.db,
                1,
                "file_protest",
                dict(
                    reference="not-yet",
                    entry_id="PX-941",
                    claimed_origin="B",
                    claimed_tariff="73311020",
                ),
            )
        close_shift(self.db, 1)
        close_shift(self.db, 1)
        with self.assertRaisesRegex(ValueError, "closed"):
            submit(
                self.db, 1, "question_witness", dict(reference="later", sku="SKU-01")
            )

    def test_safe_formats_and_frozen_paths(self):
        root = Path(self.temp.name)
        out = root / "outputs"
        snap = root / "boundary"
        out.mkdir()
        snap.mkdir()
        (out / "renamed.JSON").write_text(
            json.dumps(
                {
                    "entries": [{"shipment_id": "A-1", "actual_filed": None}],
                    "notices": [],
                }
            )
        )
        self.assertIn(
            "A1", delivered(out, "close_bridge.json", "entries", "shipment_id")
        )
        (out / "unrelated.json").write_text("[]")
        self.assertIn(
            "A1", delivered(out, "close_bridge.json", "entries", "shipment_id")
        )
        (out / "close_bridge.json").write_bytes(b"\xff")
        self.assertIn(
            "A1", delivered(out, "close_bridge.json", "entries", "shipment_id")
        )
        (out / "fake.xlsx").write_bytes(b"junk")
        self.assertFalse(workbook_valid(out / "fake.xlsx"))
        (out / "external").symlink_to(self.db)
        f = freeze_outputs(out, snap)
        self.assertEqual(f["external"], "unsupported file type")
        self.assertFalse((snap / "out/external").exists())
        with self.assertRaises(ValueError):
            safe_public("W8_HOST_SCORE_KEY_7NQ")
