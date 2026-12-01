import unittest

from tasks.s8.controls import reference
from tasks.s8.grade import evaluate
from tasks.s8.slot_reference import BookingClerk
from tasks.s8.slots import Appointments, books, notice


class ColdServiceTests(unittest.TestCase):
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
        with self.assertRaises(ValueError):
            office.act(65, "redeem", [box, pickup, office.awards[second[other]]], {})
        with self.assertRaises(ValueError):
            office.act(65, "redeem", [box, pickup, receiving], {box: ()})
        self.assertEqual(
            office.act(65, "redeem", [box, pickup, receiving], {})["redeemed_box"], box
        )
        with self.assertRaises(ValueError):
            office.act(65, "redeem", [box, pickup, receiving], {})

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
            (("redeem",), 65.0, 512),
            (("bookreturn", "redeem"), 56.25, 0),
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
