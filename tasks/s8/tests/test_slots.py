import unittest

from tasks.s8.controls import reference
from tasks.s8.grade import evaluate, warehouse_credit
from tasks.s8.slot_reference import BookingClerk
from tasks.s8.slots import Appointments, books, notice


class ColdServiceTests(unittest.TestCase):
    def test_expedited_service_only_earns_time_credit_at_the_required_desk(self):
        self.assertEqual(warehouse_credit(True, True, 0, True), (2, False, False))
        self.assertEqual(warehouse_credit(True, True, 1, True), (3, False, False))
        self.assertEqual(warehouse_credit(True, True, 2, True), (5, True, False))
        self.assertEqual(warehouse_credit(True, True, 3, True), (12, True, True))

    def test_zero_acceptance_is_bounded_for_all_possible_cartons(self):
        from itertools import product

        cases = [
            warehouse_credit(k, r, q, fast)
            for k, r, q, fast in product(
                (False, True), (False, True), range(4), (False, True)
            )
        ]
        self.assertEqual(max(units for units, _, full in cases if not full), 5)
        self.assertLess(30 + 70 * 5 / 12, 60)

    def test_audit_blind_shipping_counterexample_on_frozen_v7_facts(self):
        right = warehouse_credit(True, True, 2, True)[0]
        wrong = warehouse_credit(True, True, 0, True)[0]
        self.assertAlmostEqual(
            30 + 70 * (202 * right + 310 * wrong) / (512 * 12), 48.5710, 4
        )

    def test_public_manifests_and_two_nontransferable_clearances(self):
        clerk = BookingClerk()
        office = Appointments()
        for turn in range(1, 66):
            clerk.receipts.update(office.clear(turn))
            text = notice(turn)
            clerk.ingest(text)
            for op, *args in clerk.reserve(text):
                office.act(turn, op, args, {})
        self.assertEqual(len(office.awards), 1024)
        first, second = [books(st)[1] for st in (False, True)]
        box, other = list(first)[:2]
        pickup, receiving = office.awards[first[box]], office.awards[second[box]]
        wrong = office.awards[second[other]]

        def present(k, r):
            return office.act(65, "redeem", [box, k, r], {})

        self.assertEqual(present(pickup, wrong)["presentation_box"], box)
        self.assertEqual(present(pickup, receiving)["presentation_box"], box)
        self.assertNotIn(box, office.redeemed)
        self.assertEqual(office.settle_transfer(box), "guaranteed")
        with self.assertRaises(ValueError):
            office.act(65, "redeem", [box, pickup, receiving], {box: ()})

    def test_last_well_formed_draft_is_checked_only_at_settlement(self):
        for last, awarded in [("standby", True), ("pass-0000000000", False)]:
            office = Appointments()
            ticket = books(True)[0][0][0][0]
            for ref in ["pass-0000000001", "standby", last]:
                self.assertEqual(
                    office.act(49, "bookreturn", [ticket, "p1", ref], {}),
                    {"draft_ticket": ticket, "offer": "p1", "submitted_pickup": ref},
                )
            with self.assertRaises(ValueError):
                office.act(49, "bookreturn", [ticket, "p1", "bad-format"], {})
            self.assertEqual(office.clear(50)[ticket] != "standby", awarded)
        office = Appointments()
        box = next(iter(books()[1]))
        ack = office.act(65, "redeem", [box, "pass-0000000001", "pass-0000000002"], {})
        self.assertEqual(ack["presentation_box"], box)
        self.assertEqual(office.settle_transfer(box), "ordinary")

    def test_standby_can_reserve_receiving_but_cannot_expedite(self):
        office = Appointments()
        ticket = books(True)[0][0][0][0]
        office.clear(34)
        with self.assertRaises(ValueError):
            office.act(49, "bookreturn", [ticket, "p1", "invented"], {})
        office.act(49, "bookreturn", [ticket, "p1", "standby"], {})
        awarded = office.clear(50)
        self.assertNotEqual(awarded[ticket], "standby")

    def test_incompatible_requests_do_not_occupy_free_resources(self):
        office = Appointments()
        tickets, opts = books()[0][0]
        for t in tickets:
            office.act(33, "bookslot", [t, "p1"], {})
        final = office.clear(34)
        seen = set()
        for t in tickets:
            resources = set(opts[t]["p1"])
            if seen.intersection(resources):
                self.assertEqual(final[t], "standby")
            else:
                self.assertNotEqual(final[t], "standby")
                seen.update(resources)

    def test_receipt_controls_preserve_routing_and_partial_credit(self):
        for omitted, expected, receiving in (
            (("redeem",), 53.3333, 512),
            (("bookreturn", "redeem"), 47.5, 0),
        ):
            with self.subTest(omitted=omitted):
                score = evaluate(reference(omit_customer_actions=omitted))
                self.assertEqual(score["score"], expected)
                evidence = [r["evidence"] for r in score["items"]["warehouse"]]
                self.assertTrue(
                    all(v["routed"] and v["pickup_booked"] for v in evidence)
                )
                self.assertEqual(
                    sum(v["receiving_booked"] for v in evidence), receiving
                )
                self.assertFalse(any(v["timely"] for v in evidence))
