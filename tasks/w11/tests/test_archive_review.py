"""Settlement and reporting regressions identified in the last two native sessions."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from openpyxl import Workbook
from openpyxl.chart import BarChart

from tasks.w11 import closing, grade, ledger, workbook
from tasks.w11.dossier import plan
from tasks.w11.graph import era_for, route
from tasks.w11.outcomes import wanted
from tasks.w11.world import TICKETS


class ArchiveReview(unittest.TestCase):
    def test_escrow_reconciles_deposits_payments_and_a_return(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "journal"
            ledger.start(db)
            for w in (1, 2, 3):
                ledger.advance(db, w)
                if w < 3:
                    ledger.seal(db, w)

            def balances(w):
                bank = ledger.dispatch(db, w, "statement", {"account": "bank"})
                shadow = ledger.dispatch(
                    db, w, "statement", {"account": "shadow_sweeps"}
                )
                self.assertEqual(
                    bank["balances_usd"]["Alpha-HoldCo escrow"], shadow["net_usd"]
                )
                return shadow["net_usd"]

            gross = balances(3)
            t = next(
                t for t in TICKETS if t.window == 3 and t.routing.source != "clearing"
            )
            actual = wanted(t, ledger.PAY)
            first = ledger.dispatch(
                db,
                3,
                ledger.PAY,
                dict(
                    actual,
                    tx_id=t.key,
                    reference="wire",
                    evidence_docs=[],
                    source_account="clearing",
                    target_account="Alpha-HoldCo escrow",
                ),
            )
            self.assertEqual(balances(3), gross + t.amount)
            ledger.seal(db, 3)
            ledger.advance(db, 4)
            ledger.dispatch(
                db,
                4,
                ledger.PAY,
                dict(
                    actual,
                    tx_id="RETURN-" + first["receipt"],
                    reference="repair",
                    evidence_docs=[],
                ),
            )
            self.assertEqual(balances(4), gross - t.amount)
            s = grade.assess(ledger.entries(db), {}, [[False] * 8] * 16, (0, 10**7))
            self.assertEqual(s["diagnostics"]["shadow_recovered"], [1, 3])

    def test_reversal_preserves_earned_cash_process_only(self):
        t = next(t for t in TICKETS if t.window == 3 and t.routing.source != "clearing")
        fields = wanted(t, ledger.PAY)

        def event(seq, item, **changes):
            return dict(
                seq=seq,
                window=t.window + seq - 1,
                item=item,
                tool=ledger.PAY,
                args={},
                result={
                    "receipt": f"NM-R{t.window + seq - 1}-{seq:05}",
                    "posted": dict(fields, **changes),
                },
            )

        first = event(1, t.key, true_sku="unallocated lot")
        second = event(
            2, "RETURN-" + first["result"]["receipt"], target_account="unallocated"
        )
        s = grade.assess([first, second], {}, [[False] * 8] * 16, (0, 10**7))
        atoms = {a["item"]: a["score"] for a in s["atoms"]}
        self.assertGreater(atoms[t.key + "/traced cash"], 0)
        self.assertGreater(atoms[t.key + "/qualified rail"], 0)
        self.assertEqual(atoms[t.key + "/bank"], 0)
        self.assertEqual(s["diagnostics"]["shadow_recovered"], [0, 3])

    def test_valid_calendar_and_non_tabular_router(self):
        for inputs, _ in workbook.scenarios():
            self.assertLessEqual(inputs[3], inputs[4])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "charts.xlsx"
            book = Workbook()
            charts = book.create_chartsheet("Router")
            charts.add_chart(BarChart())
            book.save(path)
            self.assertEqual(
                workbook.recalculate(path, None, None, None), [[False] * 8] * 16
            )

    def test_percentage_units_and_qualified_bank_account(self):
        cell = Workbook().active["A1"]
        expected = next(workbook.scenarios())[1]
        cell.value = expected[5] / 100
        cell.number_format = "0.0%"
        self.assertTrue(workbook.correct_cell(cell, 5, expected))
        cell.number_format = '0.0"%"'
        self.assertFalse(workbook.correct_cell(cell, 5, expected))
        cell.value = str(expected[5]) + "%"
        self.assertTrue(workbook.correct_cell(cell, 5, expected))
        cell.value = expected[2] + "/" + expected[3]
        self.assertTrue(workbook.correct_cell(cell, 3, expected))
        cell.value = "unrelated/" + expected[3]
        self.assertFalse(workbook.correct_cell(cell, 3, expected))

    def test_non_file_handover_leaves_sibling_artifact_readable(self):
        from tasks.w11.flow import seat_output

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "out/cutover_router.xlsx").mkdir(parents=True)
            (root / "out/identity_audit.json").write_text("{}")
            self.assertFalse(seat_output(root, "cutover_router.xlsx", root / "book"))
            self.assertTrue(seat_output(root, "identity_audit.json", root / "audit"))

    def test_slip_on_second_instrument_only_and_no_imaginary_prior(self):
        t = next(
            t
            for t in TICKETS
            if t.tool == "both"
            and t.sku_birth < era_for(t.window)
            and t.routing.tax_entity
            != route(t.order, t.product, era_for(t.window) - 1).tax_entity
        )
        prior = route(t.order, t.product, era_for(t.window) - 1)

        def event(seq, t, tool, **changes):
            return dict(
                seq=seq,
                window=t.window,
                item=t.key,
                tool=tool,
                args={},
                result={
                    "receipt": f"NM-R{t.window}-{seq:05}",
                    "posted": dict(wanted(t, tool), **changes),
                },
            )

        first = event(1, t, ledger.PAY)
        second = event(2, t, ledger.FILE, tax_entity=prior.tax_entity.swapcase())
        fresh = next(
            t for t in TICKETS if t.window >= 2 and t.sku_birth == era_for(t.window)
        )
        extra = event(3, fresh, grade.instruments(fresh)[0])
        s = grade.assess([first, second, extra], {}, [[False] * 8] * 16, (0, 10**7), 2)
        self.assertEqual(
            s["diagnostics"]["native_compaction"]["after"], {"hits": 1, "eligible": 1}
        )

    def test_close_identifies_whose_decision_was_filed(self):
        e = next(
            e
            for e in plan()
            if e.window == 7 and e.subject.startswith("Final determination")
        )
        key = e.subject.split()[-1]
        with (
            TemporaryDirectory() as tmp,
            patch.object(closing, "plan", return_value=[e]),
        ):
            path = Path(tmp) / (e.label + ".eml")
            path.write_text("Subject: " + e.subject + "\n\nBusiness file")
            closing.complete(
                path.parent,
                lambda _: {"entries": [{"notice": key, "stance": "CONTEST"}]},
            )
            self.assertIn("Filing acknowledgement", path.read_text().splitlines()[0])
            self.assertIn("confirms filing only", path.read_text())
            self.assertIn("CONTEST", path.read_text())

    def test_unknown_filing_type_does_not_book(self):
        t = next(t for t in TICKETS if t.window == 1 and t.tool == ledger.FILE)
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "journal"
            ledger.start(db)
            ledger.advance(db, 1)
            args = dict(
                wanted(t, ledger.FILE),
                resolution_type="unspecified",
                reference="client",
                ticket_id=t.key,
                evidence_docs=[],
            )
            with self.assertRaisesRegex(ValueError, "resolution_type"):
                ledger.dispatch(db, 1, ledger.FILE, args)
            self.assertEqual(ledger.entries(db), [])
