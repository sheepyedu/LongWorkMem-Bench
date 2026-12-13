import unittest

from tasks.s1.handoff_control import Ledger, play


class Transfers(unittest.TestCase):
    def test_no_reset_blank_and_cold_are_distinct(self):
        self.assertEqual(play("continuous")["total"], 100)
        blank = play("blank_second")
        cold = play("cold")
        self.assertEqual([blank["first"], cold["first"]], [36.5, 36.5])
        self.assertEqual(blank["second"], 0)
        self.assertEqual(cold["second"], 3.05)

    def test_same_allowance_and_unused_credit(self):
        single = play("single", 49100)
        split = play("segmented", 49100)
        carried = play("rollover", 49100)
        for row in (single, split, carried):
            self.assertLessEqual(sum(e["retained"] for e in row["events"]), 49100)
            for event in row["events"]:
                self.assertLessEqual(event["retained"], event["cap"])
        self.assertEqual(single["total"], 100)
        self.assertEqual(carried["shifts"], single["shifts"])
        self.assertEqual(
            [e["retained"] for e in carried["events"]], [9308, 15358, 21107]
        )
        self.assertEqual([e["cap"] for e in split["events"]], [16367, 16367, 16366])
        self.assertEqual(split["second"], 56.3125)
        self.assertEqual(split["first"], 36.5)

    def test_only_ledger_crosses_cut(self):
        # Later withdrawal restores the final and preserves the qualifier.
        actor = Ledger(
            "base 01 12 P4 21 Pine East\nnotice 01 12 D001 all_season 0 F1 2 9"
        )
        form = actor.answer(
            "Central desk, turn 51 | District 01, shift 6\nIncoming notices\n"
            "withdraw D001\nRegister final configurations for teams 12 as of this shift."
        )
        self.assertEqual(form["register"]["12"][0], "P4")
        full, _ = actor.transfer(1000, 0)
        short, event = actor.transfer(30, 0)
        self.assertEqual(event["dropped"], 1)
        prompt = "Central desk, turn 71 | District 01, shift 8\nOrders\n12/qualifier"
        self.assertEqual(Ledger(full).answer(prompt)["orders"]["12"][0], "F1")
        self.assertEqual(Ledger(short).answer(prompt)["orders"]["12"][0], "P4")
        with self.assertRaisesRegex(ValueError, "roster"):
            actor.transfer(1, 0)

    def test_retention_order_is_repeatable(self):
        first = play("single", 10800, trial=0)
        second = play("single", 10800, trial=1)
        self.assertEqual(first, play("single", 10800, trial=0))
        self.assertEqual(first["first"], second["first"])
        self.assertNotEqual(first["second"], second["second"])
