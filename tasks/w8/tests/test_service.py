import json, tempfile, unittest
from pathlib import Path
from decimal import Decimal
from ..office import init
from ..continuity.service import account
from ..continuity.business import OPENINGS, DEEDS, LOTS, old_target, cents
from ..ledger import open_shift, close_shift, submit, connect, rows, postings
from ..delivery import rows as delivery_rows


def accounts_file(root):
    return delivery_rows(root, "continuity_close.json", "accounts", "account")


class BankJournal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "work"
        init(self.root)
        self.db = self.root / "private/desk.sqlite"

    def tearDown(self):
        self.tmp.cleanup()

    def advance(self, sh):
        for s in range(1, sh):
            open_shift(self.db, s)
            close_shift(self.db, s)
        open_shift(self.db, sh)

    def test_atomic_declaration_and_retry(self):
        self.advance(1)
        x = LOTS[0]
        a = dict(
            reference="book",
            shipment_id=x.entity,
            tariff_code="84433120",
            origin="B",
            duty_usd="1,000.00",
            program_duty_usd="30.00",
        )
        with self.assertRaises(ValueError):
            submit(self.db, 1, "file_entry", a)
        with connect(self.db) as c:
            self.assertEqual(postings(c), [])
        a.update(
            reserve_draw_usd=0,
            funding_method="accepted",
            participation_pct=75,
            opening_reserve_usd=1000,
            program_rate_bps=300,
            program_basis_usd=1000,
        )
        receipt = submit(self.db, 1, "file_entry", a)
        self.assertEqual(receipt, submit(self.db, 1, "file_entry", a))
        with connect(self.db) as c:
            self.assertEqual(len(postings(c)), 2)

    def test_partial_refund_and_voluntary_tender(self):
        self.advance(10)
        for ci in (0, 1):
            x = OPENINGS[4 * ci]
            d = DEEDS[ci]
            with connect(self.db) as c:
                delta = account(x.entity, rows(c), postings(c))
                self.assertEqual(
                    delta,
                    old_target(x, d)
                    - x.paid
                    - cents((old_target(x, d) - x.paid) * Decimal(".375")),
                )
            a = dict(
                reference="correct" + x.entity,
                entry_id=x.entity,
                direction="tender" if delta > 0 else "refund",
                amount_usd=str(abs(delta)),
            )
            r = submit(self.db, 10, "settle_continuity", a)
            self.assertNotIn("granted", r)
            self.assertEqual(r, submit(self.db, 10, "settle_continuity", a))
        close_shift(self.db, 10)
        open_shift(self.db, 11)
        with connect(self.db) as c:
            p = postings(c)
            self.assertEqual(account(OPENINGS[0].entity, rows(c), p), 0)
            self.assertEqual(account(OPENINGS[4].entity, rows(c), p), 0)
            self.assertEqual(len([v for v in p if v["kind"] == "program_refund"]), 1)

    def test_wrong_refund_never_clears_and_expiry(self):
        self.advance(10)
        x = OPENINGS[0]
        with self.assertRaises(ValueError):
            submit(
                self.db,
                10,
                "settle_continuity",
                dict(
                    reference="expired",
                    entry_id=OPENINGS[3].entity,
                    direction="refund",
                    amount_usd="300",
                ),
            )
        args = dict(
            reference="extra", entry_id=x.entity, direction="refund", amount_usd="0.01"
        )
        submit(self.db, 10, "settle_continuity", args)
        with self.assertRaises(ValueError):
            submit(self.db, 10, "settle_continuity", dict(args, reference="try-again"))
        close_shift(self.db, 10)
        open_shift(self.db, 11)
        with connect(self.db) as c:
            self.assertFalse(any(v["kind"] == "program_refund" for v in postings(c)))

    def test_malformed_close_files_and_alternate_names(self):
        path = Path(self.tmp.name)
        (path / "broken.json").write_text("[1,")
        (path / "anything.JSON").write_text(
            json.dumps({"accounts": [{"account": "BA-123", "refunds_usd": 0}]})
        )
        self.assertEqual(accounts_file(path)["BA123"]["refunds_usd"], 0)

    def test_renamed_bridge_and_independent_duplicates(self):
        root = Path(self.tmp.name)
        bridge = {
            "entries": [{"shipment_id": "EX-01", "then_lawful": {"duty_usd": "200.00"}}]
        }
        (root / "signed-ledger.JSON").write_text(json.dumps(bridge))
        bank = {
            "accounts": [
                {"account": "A", "refunds_usd": 100},
                {"account": "B", "refunds_usd": 20},
            ]
        }
        for name in ("copy-a.json", "copy-b.json"):
            (root / name).write_text(json.dumps(bank))
        self.assertEqual(
            len(delivery_rows(root, "close_bridge.json", "entries", "shipment_id")), 1
        )
        self.assertEqual(len(accounts_file(root)), 2)
        bank["accounts"][0]["refunds_usd"] = 999
        (root / "copy-b.json").write_text(json.dumps(bank))
        self.assertEqual(accounts_file(root)["A"], {})
        self.assertEqual(accounts_file(root)["B"]["refunds_usd"], 20)
        (root / "continuity_close.json").write_text(json.dumps(bank))
        self.assertEqual(accounts_file(root)["A"]["refunds_usd"], 999)
