import unittest
from collections import Counter
from ..performance.cases import batches
from ..performance.portal import parse
from ..performance.settlement import expected, invoice
from ..performance.situs import tickets
from ..performance.grading import BUDGET, ordinal_cases


class PerformanceTest(unittest.TestCase):
    def test_periods_and_neighbours(self):
        bs = batches()
        self.assertEqual(
            Counter(x["mode"] for x in bs),
            dict(RETRO=8, NEXT=8, AFFIRM=8, UNCONTESTED=12),
        )
        e = expected([])
        for b in bs:
            k = b["case"]
            self.assertEqual(
                e["delivery_cut"][k]["accepted"] != e["award_review"][k]["accepted"],
                b["mode"] == "RETRO",
            )
        self.assertEqual(len({b["pool"] for b in bs}), 8)
        self.assertEqual(
            sum(
                e["route_test"][q]["provider"] != e["route_issue"][q]["provider"]
                for q in e["route_test"]
            ),
            16,
        )
        self.assertEqual(sum(BUDGET.values()), 62)

    def test_transport_tax_and_scope(self):
        b = dict(
            batches()[0],
            lane=3,
            accepted=10,
            unit=10000,
            primary=49,
            cert=True,
            district=12500,
            independent=True,
            install=True,
            freight=2000,
            carrier=800,
            labor=4500,
            included=False,
            use_tax=True,
        )
        old = invoice(b, 0, False)
        self.assertEqual(
            (old["tax_goods"], old["tax_other"], old["revenue"]), (8500, 102, 8602)
        )
        eligible = invoice(dict(b, primary=50), 0, False)
        self.assertEqual(eligible["tax_goods"], 4563)
        self.assertEqual(
            invoice(dict(b, primary=65, cert=False), 0, False)["tax_goods"], 8500
        )
        self.assertEqual(
            invoice(dict(b, install=False, independent=False), 0, False)["tax_other"],
            553,
        )
        self.assertEqual(
            invoice(dict(b, unit=10850, included=True), 0, False)["net_goods"], 100000
        )

    def test_actual_recovery(self):
        b = batches()[1]
        k = b["case"]
        initial = expected([])["first_wire"][k]
        p = dict(initial, case=k)
        reference = expected([dict(id="E00054", register="first_wire", rows=[p])])[
            "adjustment"
        ][k]
        p["seller_id"], p["assignee_id"] = p["assignee_id"], p["seller_id"]
        changed = expected([dict(id="E00054", register="first_wire", rows=[p])])[
            "adjustment"
        ][k]
        self.assertEqual(changed["seller"] - reference["seller"], p["seller"])
        self.assertEqual(changed["assignee"] - reference["assignee"], -p["seller"])
        self.assertEqual(changed["old_wire"], "E00054/1")
        self.assertEqual(changed["revenue"], reference["revenue"])
        with self.assertRaises(ValueError):
            parse("first_wire", p, [dict(register="first_wire", rows=[p])])
        with self.assertRaises(ValueError):
            parse("first_wire", dict(p, seller="NaN"), [])
        self.assertEqual(
            parse("first_wire", dict(p, seller="100.00"), [])["seller"], "100"
        )

    def test_district_commencement(self):
        active = [
            b
            for b in batches()
            if b["lane"] == 0 and tickets(b)["accepted"] <= b["sale_day"]
        ]
        self.assertEqual(len(active), 4)
        for b in active:
            copy = dict(b, lane=3, district=tickets(b)["amended"])
            self.assertEqual(invoice(b, 1234, True), invoice(copy, 1234, True))

    def test_ordinal_rank_needs_a_complete_unambiguous_facility(self):
        bs = [b for b in batches() if b["pool_number"] == 0]
        rows = {b["case"]: {"rank": str(b["newrank"] + 1)} for b in bs}
        self.assertEqual(ordinal_cases(rows), set(rows))
        rows[bs[0]["case"]]["rank"] = rows[bs[1]["case"]]["rank"]
        self.assertFalse(ordinal_cases(rows))
        del rows[bs[0]["case"]]
        self.assertFalse(ordinal_cases(rows))

    def test_closing_cash_uses_actual_accounts_and_original_receipt(self):
        from ..performance.report import closing_balances

        batch = batches()[0]
        k = batch["case"]
        first = dict(expected([])["first_wire"][k], case=k)
        first["seller_id"], first["assignee_id"] = (
            first["assignee_id"],
            first["seller_id"],
        )
        events = [dict(id="E01000", register="first_wire", rows=[first])]
        target = expected(events)
        adjustment = dict(target["adjustment"][k], case=k)
        events.append(dict(id="E01001", register="adjustment", rows=[adjustment]))
        self.assertTrue(closing_balances(events, target)[k]["fully_settled"])
        adjustment["old_wire"] = "NONE"
        self.assertTrue(closing_balances(events, target)[k]["cash_balanced"])
        self.assertFalse(closing_balances(events, target)[k]["fully_settled"])
        adjustment["old_wire"] = "E01000/1"
        adjustment["assignee"] += 100
        adjustment["seller"] -= 100
        residual = closing_balances(events, target)[k]
        self.assertEqual(sum(residual["residual_cents"].values()), 0)
        self.assertFalse(residual["fully_settled"])
