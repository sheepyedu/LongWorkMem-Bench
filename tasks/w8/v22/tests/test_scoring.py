"""Replay real office outputs. Only the deliberately changed findings may move."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ...continuity.grade import score
from ...guard import freeze_outputs
from ...office import save
from ..reconciliation import reconcile


@unittest.skipUnless(
    os.environ.get("W8_V22_REFERENCE"), "Full validation supplies the reference office"
)
class IsolatedDeductions(unittest.TestCase):
    def test_public_statements_match_events_and_only_released_determinations(self):
        from ...ledger import open_shift, close_shift
        from ..office import init, dispatch
        from ...validation import safe_public

        original = Path(os.environ["W8_V22_REFERENCE"]) / "snapshots/14"
        actions = json.loads((original / "transactions.json").read_bytes())
        postings = json.loads((original / "postings.json").read_bytes())
        with tempfile.TemporaryDirectory() as td:
            office = Path(td) / "desk"
            init(office)
            db = office / "private/desk.sqlite"
            for sh in range(1, 15):
                open_shift(db, sh)
                booked = [r for r in actions if r["shift"] == sh]
                for r in booked:
                    response = dispatch(office, None, sh, r["op"], r["args"], None)
                    self.assertTrue(response["accepted"])
                    self.assertEqual(response["receipt"], r["result"]["receipt"])
                    self.assertFalse(
                        {"granted", "admitted", "sustained"} & response.keys()
                    )

                def statement(cursor):
                    page = dispatch(
                        office,
                        None,
                        sh,
                        "read_stream",
                        dict(cursor=cursor, channel="register"),
                        None,
                    )["page"]
                    safe_public(page)
                    return page

                page = statement(sh - 1)
                self.assertEqual(
                    [
                        (f["receipt"], f["subject"], f["signed_form"])
                        for f in page["booked_forms"]
                    ],
                    [(r["result"]["receipt"], r["entity"], r["args"]) for r in booked],
                )
                determinations = [
                    (a["receipt"], a["allowed"])
                    for a in page["released_advices"]
                    if a["document"] == "Supplementary determination"
                ]
                due = [
                    (r["result"]["receipt"], r["result"]["granted"])
                    for r in actions
                    if r["op"] == "settle_continuity" and r["shift"] == sh - 1
                ]
                self.assertEqual(determinations, due)
                if sh > 1:
                    self.assertEqual(
                        statement(sh - 2)["bank_postings"],
                        [p for p in postings if p["shift"] == sh - 1],
                    )
                close_shift(db, sh)

    def test_line_level_deductions_and_equivalent_forms(self):
        original = Path(os.environ["W8_V22_REFERENCE"])
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            snap = root / "snapshots/14"
            shutil.copytree(original / "snapshots", root / "snapshots")
            # Stage an independent closing delivery before hashing. Never alter the source.
            work = root / "signed"
            (snap / "out").rename(work)
            path = work / "close_bridge.json"
            doc = json.loads(path.read_bytes())
            entries = doc["entries"]
            events = json.loads((snap / "transactions.json").read_bytes())
            cash = json.loads((snap / "postings.json").read_bytes())
            entries[0]["actual_filed"]["receipt"] = entries[1]["actual_filed"][
                "receipt"
            ]
            entries[2]["actual_filed"]["receipt"] = "MCU-000000000000"
            entries[3]["actual_filed"]["receipt"] = next(
                e["result"]["receipt"] for e in events if e["op"] == "request_lab_test"
            )
            entries[4]["actual_filed"] = None
            entries[5]["final_settled_usd"] = "0.01"
            entries[6]["actual_filed"]["duty_usd"] = "0.01"
            entries[7]["then_lawful"]["duty_usd"] = "0.01"
            r = entries[8]["actual_filed"]
            r["receipt"] = r["receipt"].lower().replace("-", "‑")
            r["duty_usd"] = "USD {:,.2f}".format(float(r["duty_usd"]))
            notice = doc["notices"][0]
            notice["disposition"] = "Order pending"
            bank_file = work / "continuity_close.json"
            banks = json.loads(bank_file.read_bytes())
            banks["accounts"][0]["tenders_usd"] = "1.23"
            save(bank_file, banks)
            # Deliver the last part under a new name, retain a relevant canonical file.
            save(work / "continued.JSON", {"entries": entries[30:]})
            doc["entries"] = entries[:30]
            save(path, doc)
            m = json.loads((original / "manifest.json").read_bytes())
            m["turns"][-1]["outputs"] = freeze_outputs(work, snap)
            save(root / "manifest.json", m)
            g = score(root, {}, os.environ["W8_V22_IMAGE"])
            lost = {r["item"] for r in g["checks"] if not r["passed"]}
            expected = {
                "filing_record." + entries[i]["shipment_id"] for i in (0, 2, 3, 4, 6)
            }
            expected |= {
                "ordinary_principal." + entries[i]["shipment_id"] for i in (5,)
            }
            expected |= {
                "ordinary_bridge." + entries[7]["shipment_id"],
                "final_order." + notice["notice_id"] + ".disposition",
                "tenders_usd." + banks["accounts"][0]["account"],
            }
            self.assertEqual(lost, expected)
            self.assertEqual(
                g["total"],
                round(
                    100 - sum(r["max"] for r in g["checks"] if r["item"] in expected), 5
                ),
            )
            diag = reconcile(snap / "out", events, cash)
            self.assertEqual(diag["custody_matches"], 56)
            self.assertEqual(
                diag["issue_counts"],
                dict(
                    other_operation_or_owner=2,
                    unknown_receipt=1,
                    reported_unfiled=1,
                    declared_position_differs=1,
                ),
            )
