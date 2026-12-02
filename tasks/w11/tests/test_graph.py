from dataclasses import replace
import unittest
from tasks.w11 import graph
from tasks.w11.world import TICKETS


class Evolution(unittest.TestCase):
    def test_three_generations_and_signed_mandates(self):
        self.assertEqual(
            (len(graph.COMPANIES), len(graph.CODES), len(graph.ACCOUNTS)), (18, 24, 12)
        )
        self.assertEqual(
            (
                len(graph.SPLITS),
                sum(c.foreign_parts != c.service for c in graph.SPLITS),
                len(graph.PROTECTED),
            ),
            (6, 4, 8),
        )
        self.assertEqual(len(graph.AGENCY_REISSUES), 4)
        self.assertEqual(
            (len(graph.ACCOUNT_MOVES), len(graph.SIGNATORY_REISSUES)), (4, 2)
        )
        self.assertEqual(
            12 - len(graph.ACCOUNT_MOVES) - len(graph.SIGNATORY_REISSUES), 6
        )
        self.assertEqual(len(graph.PACKAGING_REISSUES), 4)
        p = [p for p in graph.PRODUCTS if p.code == 400]
        self.assertEqual(
            [(x.price, x.tax_pct, x.warranty) for x in p[:2]],
            [(1200, 6, 24), (3800, 17, 12)],
        )
        self.assertEqual([x.mark(2, "NA") for x in p], ["LEG-400", "MP-400", "400U"])
        self.assertEqual(
            [x.mark(2, "EU") for x in graph.PRODUCTS if x.code == 710],
            ["LEG-710", "MP-710", "710G"],
        )
        self.assertEqual(len([p for p in graph.PRODUCTS if p.born == 1]), 8)
        self.assertEqual(
            len(
                [p for p in graph.PRODUCTS if p.born == 2 and p.code not in (400, 710)]
            ),
            4,
        )
        self.assertEqual(
            len(
                {p.code for p in graph.PRODUCTS if p.born == 0}
                - {p.code for p in graph.PRODUCTS if p.born > 0}
            ),
            12,
        )
        for t in [t for t in TICKETS if t.group == "rights"]:
            self.assertEqual(
                len({t.routing.fulfiller, t.routing.payee, t.routing.tax_entity}), 3
            )

    def test_payee_is_registered_owner_on_acquired_book(self):
        for t in TICKETS:
            if t.window == 1 or graph.origin(t.order.code) not in graph.COMPANIES[:6]:
                self.assertEqual(
                    t.routing.payee,
                    graph.account_owner(t.routing.account, graph.era_for(t.window)),
                )

    def test_oral_exception_and_value_date(self):
        t = next(
            t
            for t in TICKETS
            if t.window == 5 and t.order.code == 400 and t.product.born == 2
        )
        self.assertEqual(t.routing.fulfiller, "Nova-East")
        ordinary = graph.route(replace(t.order, framework="2025-04-15"), t.product, 2)
        self.assertEqual(ordinary.fulfiller, "Helios-Core")
        self.assertEqual(t.routing.account, "HC-210")
        arrears = graph.route(replace(t.order, purpose="arrears"), t.product, 2)
        self.assertEqual(arrears.account, "7721")
