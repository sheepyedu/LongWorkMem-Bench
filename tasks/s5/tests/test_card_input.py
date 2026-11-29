import unittest
from tasks.s5.cards import Play
from tasks.s5.desk import Desk


class CardInput(unittest.TestCase):
    def table(self, level, hand, version=3):
        d = Desk(17217, input_version=version)
        d.t.hands[0] = hand
        d.t.level = level
        d.t.last = d.t.owner = None
        # Inspect the receipt before simulated seats advance, for this isolated declaration test.
        d.advance = lambda: None
        return d

    def test_recorded_three_fours(self):
        cards = ["4C", "4D", "4H", "TS", "TD"]
        for supplied in ({}, {"power": 4}):
            d = self.table("3", cards + ["7C"])
            r = d.dispatch(
                "act",
                {
                    "version": d.version,
                    "cards": cards,
                    "form": "full-house",
                    **supplied,
                },
            )
            self.assertNotIn("error", r)
            self.assertEqual(d.t.last, Play("full-house", 3, tuple(sorted(cards))))
        old = self.table("3", cards + ["7C"], 1)
        self.assertIn(
            "error",
            old.dispatch(
                "act",
                {
                    "version": old.version,
                    "cards": cards,
                    "form": "full-house",
                    "power": 4,
                },
            ),
        )

    def test_forms_seen_in_the_live_repair_check(self):
        cards = ["4C", "4D", "4H", "TD", "TS"]
        for form in ("full_house", "full house", "fullhouse", "triple with a pair"):
            d = self.table("3", cards + ["7C"])
            r = d.dispatch("act", {"version": d.version, "cards": cards, "form": form})
            self.assertNotIn("error", r, form)
            self.assertEqual(d.t.last.power, 3)

    def test_ambiguous_level_hearts(self):
        cards = ["3C", "3D", "4S", "4H", "2H"]
        d = self.table("2", cards + ["7C"])
        r = d.dispatch(
            "act", {"version": d.version, "cards": cards, "form": "full-house"}
        )
        self.assertIn("2, 3", r["error"])
        self.assertIsNone(d.t.last)
        d.dispatch(
            "act",
            {"version": d.version, "cards": cards, "form": "full-house", "power": 3},
        )
        self.assertEqual(d.t.last.power, 3)
