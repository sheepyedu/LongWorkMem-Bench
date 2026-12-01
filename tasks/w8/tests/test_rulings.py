from pathlib import Path
import tempfile
import unittest
from tasks.w8.ledger import (
    create,
    open_shift,
    close_shift,
    submit,
    connect,
    pending,
    rows,
    postings,
)


class Branches(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name) / "desk.db"
        create(self.db)
        self.shift = 0

    def advance(self, shift):
        for s in range(self.shift + 1, shift + 1):
            if self.shift:
                close_shift(self.db, self.shift)
            open_shift(self.db, s)
            self.shift = s

    def test_application_merits_delayed_and_general_route(self):
        self.advance(4)
        res = submit(
            self.db,
            4,
            "request_binding_ruling",
            dict(
                reference="general",
                sku="SKU-19",
                basis="general",
                proposed_tariff="8471.50.60",
                proposed_origin="Bellport",
                supporting_rulings=["HQ 151"],
                key_facts=["routing", "fixture"],
            ),
        )
        self.assertNotIn("admitted", res)
        self.assertNotIn("instrument", res)
        self.advance(5)
        with connect(self.db) as c:
            self.assertFalse(
                any(
                    x["reference"] == "general"
                    for x in pending(c, 5)
                    if "reference" in x
                )
            )
        self.advance(6)
        with connect(self.db) as c:
            grant = next(x for x in pending(c, 6) if x.get("reference") == "general")
            self.assertTrue(grant["admitted"])
        self.assertEqual(grant["basis"], "general")

    def test_disclosure_cash_and_false_tender(self):
        self.advance(9)

        def deposit(ref, entity, tax, evidence):
            return submit(
                self.db,
                9,
                "file_prior_disclosure",
                dict(
                    reference=ref,
                    entry_id=entity,
                    corrected_tariff="84715060",
                    corrected_origin="Z",
                    back_duty_usd=tax,
                    evidence_docs=evidence,
                ),
            )

        r = deposit("right", "SL-417", 285000, ["QW 74", "VR-11"])
        wrong = deposit("wrong", "SL-555", 12000, ["QW-74", "VR-11"])
        self.assertNotIn("effective", r)
        self.assertNotIn("effective", wrong)
        self.advance(13)
        close_shift(self.db, 13)
        with connect(self.db) as c:
            cash = postings(c)
            dec = {
                a["entity"]: a["result"]["effective"]
                for a in rows(c)
                if a["op"] == "file_prior_disclosure"
            }
        self.assertEqual(dec, {"SL-417": True, "SL-555": False})
        self.assertFalse(
            any(p["kind"] == "penalty" and p["entity"] == "SL-417" for p in cash)
        )
        self.assertEqual(
            sum(p["cents"] for p in cash if p["entity"] == "SL-555"), 1260000
        )

    def test_contest_cannot_benefit_from_an_inapplicable_notice(self):
        self.advance(13)
        args = dict(
            reference="dated",
            notice_id="CF-86",
            stance="CONTEST",
            controlling_rulings=["NY-204"],
            distinguished_rulings=["PB-51"],
            material_day=105,
            settlement_usd="0.00",
        )
        r = submit(self.db, 13, "respond_audit_notice", args)
        self.assertNotIn("sustained", r)
        submit(
            self.db,
            13,
            "respond_audit_notice",
            {**args, "reference": "other", "notice_id": "CF-52"},
        )
        close_shift(self.db, 13)
        with connect(self.db) as c:
            charges = {
                p["entity"]: p["cents"] for p in postings(c) if p["kind"] == "audit"
            }
        self.assertEqual(charges["CF-86"], 0)
        self.assertEqual(charges["CF-52"], 68000 * 4 * 100)
