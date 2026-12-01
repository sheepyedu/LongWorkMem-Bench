import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

from tasks.w7.archive import ROWS, TOTAL, quota
from tasks.w7.business import History, orders
from tasks.w7.flow import files
from tasks.w7.horizon import solve
from tasks.w7.ledger import close, create, submit
from tasks.w7.materials import release
from tasks.w7.production import dispatch


class Contracts(unittest.TestCase):
    def test_fixed_inventory_and_reproducible_book(self):
        self.assertEqual(sum(TOTAL.values()), 8240)
        self.assertEqual(sum(sum(v) for v in ROWS.values()), 1525000)
        for kind, n in TOTAL.items():
            self.assertEqual(sum(quota(kind, d) for d in range(1, 13)), n)
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp) / n for n in ("a", "b")]
            for root in roots:
                release(root, 7, History(), {"option": False, "rush": False})
            self.assertEqual(files(roots[0]), files(roots[1]))
            wb = load_workbook(
                roots[0] / "inbox/07/Q2_Master_Ops_Model_v4.xlsx", read_only=True
            )
            self.assertEqual(len(wb.sheetnames), 8)
            wb.close()

    def test_source_flip_changes_actual_component_genealogy(self):
        with tempfile.TemporaryDirectory() as tmp:
            observations = []
            for vendor in ("SUP-03", "SUP-04"):
                db = Path(tmp) / vendor
                create(db)
                for d in range(1, 6):
                    close(db, d)
                submit(db, 6, "buy", "component_source", {"vendor": vendor})
                submit(db, 6, "work", "book", {"week": 6, "lines": {"L3": ["W06-C07"]}})
                state = close(db, 6)
                self.assertEqual(state["bookings"]["6"]["rejected"], [])
                observations.append(state["lots"][0]["supplier"])
            self.assertEqual(observations, ["SUP-03", "SUP-04"])

    def test_solver_certificate_and_equal_routes(self):
        s = {"option": True, "rush": True, "rival": {}, "previous": {}, "canceled": []}
        value, plan = solve(9, 10, s)
        total = 0
        before = {}
        last = {}
        for d, lines in sorted(plan.items()):
            _, bad, before, last, net = dispatch(
                orders(d, True, True), d, lines, before, last
            )
            self.assertFalse(bad)
            total += net
        self.assertEqual(total, value)

    def test_historical_refund_and_negative_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "operations"
            create(db)
            for day in range(1, 3):
                close(db, day)
            with self.assertRaises(ValueError):
                submit(
                    db,
                    3,
                    "reusable",
                    "file_refund",
                    {"declarations": True, "usd": 240000},
                )
            submit(
                db,
                3,
                "reusable",
                "file_refund",
                {"declarations": ["EX-417", "EX-310"], "usd": 240000},
            )
            for day in range(3, 9):
                state = close(db, day)
            self.assertEqual(state["cash"], 1280000)

    def test_export_entry_alias_and_irreversible_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "desk"
            create(db)
            for day in (1, 2):
                close(db, day)
            claim = {"usd": "$240,000.00", "entries": [" ex-310 ", "EX-417"]}
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                submit(
                    db, 3, "claim", "file_refund", {**claim, "declarations": ["EX-418"]}
                )
            receipt = submit(
                db,
                3,
                "claim",
                "file_refund",
                {**claim, "declarations": ["Freight adjustment included"]},
            )
            self.assertEqual(
                receipt["declaration_numbers_received"], ["EX-310", "EX-417"]
            )
            for day in range(3, 9):
                state = close(db, day)
            self.assertEqual(state["cash"], 1280000)

    def test_input_lot_cannot_count_as_production_hold(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "desk"
            create(db)
            for day in range(1, 10):
                close(db, day)
            with self.assertRaisesRegex(ValueError, "production IDs"):
                submit(db, 10, "legal", "isolate", {"lots": ["LOT-A-204"]})
            result = submit(
                db, 10, "legal", "isolate", {"lots": [], "risk_notices": []}
            )
            self.assertEqual(result["held"], [])

    def test_unapproved_spot_purchase_and_actual_issue(self):
        for produce in (False, True):
            with self.subTest(produce=produce), tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / "desk"
                create(db)
                for day in range(1, 5):
                    close(db, day)
                submit(db, 5, "reserve", "substitute", {"client": "C03"})
                close(db, 5)
                if produce:
                    submit(
                        db,
                        6,
                        "release",
                        "book",
                        {"week": 6, "lines": {"L3": ["W06-C03"]}},
                    )
                for day in (6, 7, 8):
                    state = close(db, day)
                reversals = [
                    c
                    for c in state["charges"]
                    if c["reason"] == "batch acceptance reversed"
                ]
                self.assertEqual(len(reversals), int(produce))
                if produce:
                    self.assertEqual(
                        reversals[0]["usd"],
                        next(j.margin for j in orders(6) if j.client == "C03"),
                    )

    def test_alternate_signed_site_preserves_historical_exhibits(self):
        with tempfile.TemporaryDirectory() as tmp:
            plants = []
            for flip in (False, True):
                dest = Path(tmp) / str(flip)
                (dest / "input").mkdir(parents=True)
                release(
                    dest, 1, History(plant_a_c03=flip), {"option": False, "rush": False}
                )
                plants.append(
                    (dest / "input/loan/C03 quality disposition.md").read_text()
                )
            self.assertEqual(
                plants[0].replace("status: Plant-B.", "status: Plant-A."), plants[1]
            )
            self.assertNotEqual(*plants)

    def test_closure_advice_and_release_index_follow_actual_option_and_rush(self):
        import csv
        from tasks.w7.dockets import issue_orders, key
        from tasks.w7.materials import put, table

        for option in (False, True):
            for rush in (False, True):
                with (
                    self.subTest(option=option, rush=rush),
                    tempfile.TemporaryDirectory() as tmp,
                ):
                    box = Path(tmp)
                    issue_orders(box, 9, orders(9, option, rush), table, put)
                    with (box / "week-09 release.csv").open() as src:
                        released = {r["work order"] for r in csv.DictReader(src)}
                    for suffix, confirmed in (("OPT", option), ("EXP", rush)):
                        ref = "W09-" + suffix
                        purchase = key("PO", ref)
                        message = (
                            box / "Order correspondence" / (purchase + ".eml")
                        ).read_text()
                        self.assertEqual(ref in released, confirmed)
                        self.assertEqual(
                            "supplementary slot closed" in message, not confirmed
                        )
                    self.assertEqual(len(list(box.rglob("*.eml"))), 12)
                    self.assertEqual(len(list(box.rglob("*.md"))), 24)
