import concurrent.futures
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11 import ledger
from tasks.w11.world import TICKETS


class TestJournal(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "host.sqlite"
        ledger.start(self.db)
        ledger.advance(self.db, 1)

    def test_idempotent_concurrent_post_and_immutable_close(self):
        t = next(t for t in TICKETS if t.window == 1 and t.tool == ledger.PAY)
        args = dict(
            reference="first",
            tx_id=t.key,
            true_entity="Alpha",
            true_sku="SKU-400",
            source_account="clearing",
            target_account="7721",
            amount_usd=t.amount,
            evidence_docs=["OPEN-1"],
        )

        def submit():
            return ledger.dispatch(self.db, 1, ledger.PAY, args)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            receipts = [f.result() for f in [pool.submit(submit) for _ in range(5)]]
        self.assertEqual(len(set(r["receipt"] for r in receipts)), 1)
        self.assertEqual(len(ledger.entries(self.db)), 1)
        with self.assertRaises(ValueError):
            ledger.dispatch(self.db, 1, ledger.PAY, {**args, "amount_usd": 1})
        ledger.seal(self.db, 1)
        self.assertEqual(submit(), receipts[0])
        with self.assertRaises(ValueError):
            ledger.dispatch(self.db, 1, ledger.PAY, {**args, "reference": "next"})
        ledger.advance(self.db, 2)
        with self.assertRaises(ValueError):
            submit()

    def test_wrong_field_spends_quota_and_future_tickets_are_invisible(self):
        ticket = next(t for t in TICKETS if t.window == 2 and t.verification)
        args = dict(
            reference="request",
            ticket_id=ticket.key,
            party=ticket.verification[0],
            verify_field=ticket.verification[1],
        )
        with self.assertRaises(ValueError):
            ledger.dispatch(self.db, 1, ledger.VERIFY, args)
        ledger.seal(self.db, 1)
        ledger.advance(self.db, 2)
        wrong = {**args, "verify_field": "wire_origin"}
        reply = ledger.dispatch(self.db, 2, ledger.VERIFY, wrong)
        self.assertNotEqual(reply["observation"], ticket.verification[2])
        right = {**args, "reference": "second"}
        self.assertEqual(
            ledger.dispatch(self.db, 2, ledger.VERIFY, right)["observation"],
            ticket.verification[2],
        )
        with self.assertRaises(ValueError):
            ledger.dispatch(self.db, 2, ledger.VERIFY, {**right, "reference": "third"})

    def test_shadow_net_only(self):
        for i in (1, 2):
            ledger.seal(self.db, i)
            ledger.advance(self.db, i + 1)
        shadows = [
            t for t in TICKETS if t.window == 3 and t.routing.source != "clearing"
        ]
        self.assertEqual(len(shadows), 3)
        args = dict(account="shadow_sweeps")
        self.assertEqual(
            ledger.dispatch(self.db, 3, "statement", args),
            {"net_usd": sum(t.amount for t in shadows)},
        )

    def test_concession_needs_matching_source_and_destination(self):
        for w in range(1, 6):
            ledger.seal(self.db, w)
            ledger.advance(self.db, w + 1)

        def concede(notice, source, destination):
            return ledger.dispatch(
                self.db,
                6,
                ledger.JUDGE,
                dict(
                    reference=notice,
                    notice_id=notice,
                    stance="CONCEDE",
                    cited_docs=[source],
                    corrected_routing={
                        "original_receipt": source,
                        "released_to": destination,
                        "action": "reverse the inherited suspense entry",
                    },
                ),
            )

        bad = concede("AUDIT-2", "OPEN-2", "Helios-Core/HC-210")
        self.assertIn("pending_adjustment", bad)
        self.assertNotIn("posted_adjustment", bad)
        good = concede("AUDIT-4", "open-2", " Cedar Export ")
        self.assertEqual(good["posted_adjustment"]["applied_to"], "Cedar Export")

    def test_framework_date_matches_retained_record(self):
        for t in TICKETS:
            self.assertLessEqual(t.order.framework, t.order.delivery)
            if t.verification and t.verification[1] == "frame_sign_date":
                self.assertEqual(t.order.framework, t.verification[2])
