import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from . import ledger
from .trade import *
from .docket import notices, hearing
from .score import read_bridge
from .reader import Evidence


class FiscalContract(unittest.TestCase):
    def test_partition_and_pool_rounding(self):
        self.assertEqual(len(ENTRY), 72)
        self.assertEqual(
            len({l.pick for e in ENTRY.values() for l in e.lots}),
            sum(len(e.lots) for e in ENTRY.values()),
        )
        for when, pk, value, members, shares in pools():
            self.assertEqual(sum(shares.values()), value)
            self.assertEqual(len(set(r[0] for r in members)), 4)
            self.assertEqual(set(shares), {r[1] for r in members})
            for en, parcel, _, _ in members:
                e = ENTRY[en]
                self.assertIn(parcel, due(e, optimal(BY_NAME[e.family]), when))
                self.assertGreaterEqual(
                    ledger.deadline(e, optimal(BY_NAME[e.family]), when), when
                )

    def test_cross_period_relief_and_untouched_neighbours(self):
        for f in FAMILIES:
            all_lots = [
                (e, l)
                for e in entries()
                if e.family == f.family and e.turn >= f.hearing
                for l in e.lots
            ]
            states = {
                category(f, l, entitled_holder(f, l, optimal(f), e.turn))
                for e, l in all_lots
            }
            self.assertEqual(states, {"revised", "outside", "protected"})
            ok = optimal(f)
            missed = dict(ok, elected=99)
            changed = 0
            stable = 0
            for e in entries():
                if e.family != f.family:
                    continue
                a = due(e, ok, 9)
                b = due(e, missed, 9)
                changed += any(a[k] != b[k] for k in a)
                stable += sum(a[k] == b[k] for k in a)
            self.assertGreaterEqual(changed, 2)
            self.assertGreater(stable, 0)

    def test_signed_minute_and_opening_preservation(self):
        for f in FAMILIES:
            s = terms(f)
            a = dict(
                reference="a",
                operation="petition",
                family=f.family,
                importer=f.importer,
                plant=f.plant,
                construction=f.old,
                annex=s["annex"],
            )
            r, new = ledger.transact([], 1, a)
            self.assertTrue(new and r["valid"])
            self.assertEqual(ledger.transact([r], 1, a), (r, False))
            with self.assertRaises(ValueError):
                ledger.transact([r], 1, dict(a, plant="different"))
            service = dict(
                reference="s",
                operation="service",
                family=f.family,
                mailbox=s["mailbox"],
                signatory=s["signatory"],
            )
            with self.assertRaises(ValueError):
                ledger.transact([r], 1, service)
            signed, _ = ledger.transact([r], 2, service)
            e = Evidence()
            e.testimony(f.family, hearing(f.family))
            minute = e.policy[f.family]
            form = dict(
                reference="elect",
                operation="election",
                family=f.family,
                instrument=minute["instrument"],
                effective_day=minute["cut"],
                test=minute["test"],
                transfer_contract=succession(f)["contract"],
            )
            with self.assertRaises(ValueError):
                ledger.transact([r, signed], 3, form)
            failed, _ = ledger.transact(
                [r, signed], f.hearing, dict(form, effective_day=s["cut"] - 1)
            )
            self.assertFalse(failed["valid"])
            accepted, _ = ledger.transact(
                [r, signed, failed], f.hearing + 1, dict(form, reference="revised")
            )
            self.assertTrue(accepted["valid"])

    def test_non_cash_reconciliation_and_binding_monetary_cutoffs(self):
        e = next(e for e in entries() if e.index == 0)
        filing = dict(
            operation="confirm",
            reference="reconcile",
            entry=e.entry,
            lots=original_deposits(e),
        )
        row, _ = ledger.transact([], 9, filing)
        self.assertEqual(ledger.money(row), 0)
        self.assertEqual(row["lots"], original_deposits(e))
        with self.assertRaises(ValueError):
            ledger.transact([row], 9, dict(filing, reference="duplicate"))
        new = next(e for e in entries() if e.index == 2)
        with self.assertRaises(ValueError):
            ledger.transact([], 9, dict(filing, operation="clear", entry=new.entry))

    def test_approval_is_not_cash(self):
        f = FAMILIES[1]
        e = next(e for e in entries() if e.family == f.family)
        r = ledger.event(
            8, "refund_approved", entry=e.entry, amount=120123, value_turn=10
        )
        self.assertEqual(ledger.money(r), 0)
        self.assertFalse(ledger.opening([r], 9))
        self.assertEqual(ledger.balances([r])[1][e.entry], 120123)

    def test_handover_alias_and_local_damage(self):
        e = next(iter(ENTRY))
        with TemporaryDirectory() as d:
            p = Path(d)
            (p / "report.JSON").write_text(json.dumps([{"entry": e, "paid_usd": 4}]))
            self.assertEqual(read_bridge(p)[0][e]["paid_usd"], 4)
            (p / "unreadable.json").write_text("{")
            self.assertEqual(read_bridge(p)[0][e]["paid_usd"], 4)
            (p / "report.JSON").write_text(
                json.dumps([{"entry": e, "paid_usd": 4}, {"entry": e, "paid_usd": 5}])
            )
            self.assertEqual(read_bridge(p)[0][e], {})

    def test_materials_do_not_release_future_rulings(self):
        for t in range(1, 10):
            source = "\n".join(text for _, _, text in notices(t))
            for f in FAMILIES:
                self.assertNotIn(terms(f)["notice"], source)
            if t < 8:
                self.assertNotIn("Final remission order", source)
