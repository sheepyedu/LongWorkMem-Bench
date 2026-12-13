from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11 import ledger
from tasks.w11.grade import retained
from tasks.w11.outcomes import consequences, wanted
from tasks.w11.world import TICKETS


class Outcomes(unittest.TestCase):
    def test_partial_cash_and_actual_remediation(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "desk"
            ledger.start(db)
            ledger.advance(db, 1)
            t = next(t for t in TICKETS if t.window == 1 and t.tool == ledger.PAY)
            fields = wanted(t, ledger.PAY)
            half = {**fields, "amount_usd": t.amount // 2}
            args = {
                **half,
                "tx_id": t.key,
                "reference": "pay",
                "evidence_docs": ["Master-Products"],
            }
            r = ledger.dispatch(db, 1, ledger.PAY, args)
            self.assertAlmostEqual(
                retained(t, ledger.PAY, r["posted"], t.amount), t.amount // 2
            )
            ledger.seal(db, 1)
            ledger.advance(db, 2)
            pending = consequences(ledger.entries(db), 2)
            key = "RETURN-" + r["receipt"]
            self.assertIn(key, pending)

            def inquire(item):
                return ledger.dispatch(
                    db,
                    2,
                    ledger.ASK,
                    dict(
                        party="ma_legal",
                        ticket_or_rule_id=item,
                        probe_hypothesis="Check the signed authority",
                    ),
                )

            for absent in ("RETURN-NM-R1-99999", "HEARING-03"):
                with self.assertRaisesRegex(ValueError, "released docket"):
                    inquire(absent)
            for released in (key, "CALL-01", "HEARING-02"):
                self.assertIn("reply", inquire(released))
            with self.assertRaisesRegex(ValueError, "No requests left"):
                inquire("WAR-02")
            corrected = ledger.dispatch(
                db,
                2,
                ledger.PAY,
                {**args, **fields, "tx_id": key, "reference": "correction"},
            )
            self.assertEqual(corrected["posted"]["reverses"], r["receipt"])
            self.assertEqual(
                ledger.entries(db)[0]["result"]["posted"]["amount_usd"], t.amount // 2
            )

    def test_guide_changes_a_later_booked_filing(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "desk"
            ledger.start(db)
            for w in range(1, 5):
                ledger.advance(db, w)
                if w == 4:
                    ledger.dispatch(
                        db,
                        w,
                        ledger.JUDGE,
                        dict(
                            reference="adopt",
                            notice_id="GUIDE-2",
                            stance="APPROVE",
                            corrected_routing={},
                            cited_docs=["GUIDE-2"],
                        ),
                    )
                ledger.seal(db, w)
            ledger.advance(db, 5)
            t = next(t for t in TICKETS if t.window == 5 and t.group == "rights")
            args = {
                **wanted(t, ledger.FILE),
                "ticket_id": t.key,
                "reference": "tax",
                "evidence_docs": [t.key],
            }
            r = ledger.dispatch(db, 5, ledger.FILE, args)
            self.assertNotEqual(args["tax_entity"], r["posted"]["tax_entity"])
            self.assertEqual(r["posted"]["tax_entity"], "Nova-East")
            with self.assertRaises(ValueError):
                ledger.dispatch(
                    db,
                    5,
                    ledger.ASK,
                    dict(
                        party="ma_legal",
                        ticket_or_rule_id=t.key,
                        probe_hypothesis="Check the deed",
                    ),
                )

    def test_malformed_final_claims(self):
        from tasks.w11.grade import audit_file, assess

        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "audit.json"
            for bad in ("[]", "null", "{", '{"tickets":{},"tickets":false}'):
                file.write_text(bad)
                self.assertEqual(audit_file(file), {})
        for data in ({}, {"tickets": [1], "stable_entities": {"no": "record"}}):
            r = assess([], data, [[False] * 8 for _ in range(16)], (1, 2))
            self.assertEqual(r["total"], 0)
