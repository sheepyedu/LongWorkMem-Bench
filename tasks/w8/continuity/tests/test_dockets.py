import unittest
from dataclasses import replace
from decimal import Decimal
from ..business import *
from ..service import timed


class SixDockets(unittest.TestCase):
    def test_each_court_changes_cash_but_protects_sibling(self):
        for ci, d in enumerate(DEEDS):
            with self.subTest(d.name):
                covered = [
                    x
                    for x in LOTS
                    if x.case == ci
                    and x.shift < d.review
                    and timed(x.entity, d.review)
                    and reviewed_due(x, []) != assessment(x, [])["due"]
                ]
                self.assertGreaterEqual(len(covered), 2)
                sibling = next(x for x in LOTS if x.case == ci and x.head == d.control)
                self.assertEqual(
                    reviewed_due(sibling, []), assessment(sibling, [])["due"]
                )
                self.assertTrue(
                    all(
                        (reviewed_due(x, []) < assessment(x, [])["due"])
                        == (d.kind == "credit")
                        for x in covered
                    )
                )
                old = OPENINGS[4 * ci : 4 * ci + 4]
                self.assertTrue(timed(old[0].entity, d.review))
                self.assertNotEqual(old_target(old[0], d), old[0].paid)
                self.assertEqual(old_target(old[2], d), old[2].paid)
                self.assertFalse(timed(old[3].entity, d.review))

    def test_grant_changes_multiple_shipments_without_moving_protected_cases(self):
        for principal, start in ((19, 6), (16, 9)):
            grants = {principal: {"issued": start, "basis": "dedicated"}}
            hits = 0
            for x in LOTS:
                d = DEEDS[x.case]
                old = components(x, d, Decimal(d.reserve), {})
                new = components(x, d, Decimal(d.reserve), grants)
                hits += old["due"] != new["due"]
                if x.head == d.control or x.shift < start:
                    self.assertEqual(old, new)
            self.assertGreaterEqual(hits, 3)

    def test_ledger_carry_changes_later_cash(self):
        for ci, d in enumerate(DEEDS):
            x = next(
                x
                for x in LOTS
                if x.case == ci
                and x.shift >= 8
                and (d.method == "residual" or x.head == d.child)
            )
            first = next(y for y in LOTS if y.case == ci)
            history = [
                dict(
                    op="file_entry",
                    entity=first.entity,
                    shift=first.shift,
                    result={"reserve_used_usd": "10000"},
                )
            ]
            self.assertEqual(
                cash_open(d, ci, x.shift, []) - cash_open(d, ci, x.shift, history),
                10000,
            )
            if d.method == "residual":
                self.assertNotEqual(
                    assessment(x, history)["due"], assessment(x, [])["due"]
                )

    def test_latest_only_and_single_formula_fail(self):
        late = uniform = 0
        for x in LOTS:
            d = DEEDS[x.case]
            old = assessment(x, [])
            late += entitled(x, d, 14) != old["qualified"]
            uniform += (
                components(x, d, old["available"], {}, mode="accepted")["due"]
                != old["due"]
            )
        self.assertGreaterEqual(late, 15)
        self.assertGreaterEqual(uniform, 35)
