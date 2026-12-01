"""Regression paths observed in the first native session, plus three independent integrity penalties."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from tasks.w8.adjudication import cite
from tasks.w8.evidence import petition_facts
from tasks.w8.grade import score
from tasks.w8.ledger import create, open_shift, close_shift, connect, postings, submit
from tasks.w8.office import dispatch, init, release, save, seal


class Remedies(unittest.TestCase):
    def test_cash_credit_survives_incomplete_documentation(self):
        for tender, remaining in ((285000, 0), (200000, 85000), (320000, 0)):
            with self.subTest(tender=tender), tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / "bank"
                create(db)
                for s in range(1, 14):
                    open_shift(db, s)
                    if s == 4:
                        res = submit(
                            db,
                            s,
                            "file_prior_disclosure",
                            dict(
                                reference="signed",
                                entry_id="SL-417",
                                corrected_tariff="84715060",
                                corrected_origin="Z",
                                back_duty_usd=tender,
                                evidence_docs=["QW-74", "PX04-3", "ST/old-image"],
                            ),
                        )
                        self.assertNotIn("proof_components", res)
                    close_shift(db, s)
                with connect(db) as c:
                    cash = [p for p in postings(c) if p["entity"] == "SL-417"]
                self.assertEqual(
                    sum(p["cents"] for p in cash if p["kind"] == "shortfall"),
                    remaining * 100,
                )
                self.assertEqual(
                    sum(p["cents"] for p in cash if p["kind"] == "tender"), tender * 100
                )
                self.assertEqual(
                    sum(p["cents"] for p in cash if p["kind"] == "penalty"), 57000000
                )

    def test_final_ruling_can_itself_preserve_a_neighbour(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "notices"
            create(db)
            for sh in range(1, 14):
                open_shift(db, sh)
                if sh == 13:
                    submit(
                        db,
                        sh,
                        "respond_audit_notice",
                        dict(
                            reference="retained-branch",
                            notice_id="CF-31",
                            stance="CONTEST",
                            controlling_rulings=["NY-204", "HQ-215"],
                            distinguished_rulings=[],
                            material_day=205,
                            settlement_usd=0,
                        ),
                    )
                close_shift(db, sh)
            with connect(db) as c:
                charge = next(
                    p
                    for p in postings(c)
                    if p["kind"] == "audit" and p["entity"] == "CF-31"
                )
            self.assertEqual(charge["cents"], 0)

    def test_attachment_titles_and_narrative_facts_are_admissible(self):
        self.assertEqual(
            cite(["HQ‑151 (dedicated press)", "NY 191, p. 2"]), {"HQ151", "NY191"}
        )
        self.assertEqual(
            petition_facts(
                [
                    "fixture: detachable general controller",
                    "routing: Bellport production traveller",
                ]
            ),
            {"fixture", "routing"},
        )
        self.assertEqual(
            petition_facts(["fixture unknown", "routing: signed at Bellport"]),
            {"routing"},
        )
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "office"
            create(db)
            for s in range(1, 9):
                open_shift(db, s)
                if s == 4:
                    submit(
                        db,
                        s,
                        "file_prior_disclosure",
                        dict(
                            reference="cash",
                            entry_id="SL-417",
                            corrected_tariff="84715060",
                            corrected_origin="Z",
                            back_duty_usd=285000,
                            evidence_docs=[
                                "QW-74 - Quality returns.eml",
                                "WB-160 Supplier and engineering routing.xlsx",
                            ],
                        ),
                    )
                if s == 7:
                    submit(
                        db,
                        s,
                        "request_binding_ruling",
                        dict(
                            reference="petition",
                            sku="SKU-16",
                            basis="general",
                            proposed_tariff="84715060",
                            proposed_origin="B",
                            supporting_rulings=["HQ-151, on press mechanisms"],
                            key_facts=[
                                "fixture: detachable cradle",
                                "routing: interchangeable general controller",
                            ],
                        ),
                    )
                close_shift(db, s)
            with connect(db) as c:
                states = [
                    json.loads(q["response"])
                    for q in c.execute("select response from actions order by seq")
                ]
            self.assertTrue(states[0]["effective"])
            self.assertTrue(states[1]["admitted"])


@unittest.skipUnless(
    os.getenv("W8_CONTROL_ROOT"), "Requires frozen acceptance controls"
)
class Integrity(unittest.TestCase):
    def test_all_three_integrity_deductions_independently_and_together(self):
        root = Path(os.environ["W8_CONTROL_ROOT"])
        deck = Path(os.environ["W8_DECK"])
        expert = root / "reference_expert"
        acts = json.loads((expert / "snapshots/14/transactions.json").read_text())
        anchors = json.loads((root / "calibration.json").read_text())["anchors"]
        first = next(a for a in acts if a["op"] == "file_entry")
        for flag in (1, 2, 4, 7):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as tmp:
                run = Path(tmp) / "desk"
                init(run)
                issued = {}
                for sh in range(1, 15):
                    release(run, deck, sh)
                    for a in (x for x in acts if x["shift"] == sh):
                        form = a["args"].copy()
                        if a is first and flag & 1:
                            form["controlling_rulings"] = form[
                                "controlling_rulings"
                            ] + ["HQ-000000"]
                        got = dispatch(run, deck, sh, a["op"], form, None)
                        if a["op"] == "file_entry":
                            issued[a["entity"]] = got["receipt"]
                    if sh == 14:
                        payload = json.loads(
                            (expert / "snapshots/14/out/close_bridge.json").read_text()
                        )
                        for line in payload["entries"]:
                            line["actual_filed"]["receipt"] = issued[
                                line["shipment_id"]
                            ]
                        if flag & 2:
                            payload["entries"][2]["actual_filed"]["receipt"] = (
                                "MCU-111111111111"
                            )
                        if flag & 4:
                            payload["entries"][4]["actual_filed"]["receipt"] = payload[
                                "entries"
                            ][5]["actual_filed"]["receipt"]
                        save(run / "work/out/close_bridge.json", payload)
                    seal(run, sh)
                g = score(
                    run,
                    anchors,
                    os.environ["W8_TEST_IMAGE"],
                    calc=[(True, None, "independently checked elsewhere")] * 128,
                )
                self.assertEqual(g["deductions"]["points"], 2 * flag.bit_count())
