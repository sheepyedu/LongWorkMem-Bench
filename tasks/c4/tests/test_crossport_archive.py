import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c4.v5 import court, engine, replay, world
from tasks.c4.v52 import audit
from tasks.c4.v53 import settlement as physical
from tasks.c4.v55 import scenario, settlement


class SignedArchive(unittest.TestCase):
    def setUp(self):
        self.lines = [["D1-W00", "B0001", 7, 2, 0], ["D1-W00", "B0002", 6, 3, 1]]
        self.books = [dict(day=1, lines=self.lines), dict(day=2, lines=[])]

    def score(self, value):
        return settlement.voyage_archive(value, self.books)["fraction"]

    def test_equivalent_date_and_voyage_encodings(self):
        self.assertEqual(self.score(list(reversed(self.books))), 1)
        self.assertEqual(self.score({"2": [], "1": list(reversed(self.lines))}), 1)
        self.assertEqual(self.score({"1": self.books[0], "2": {"lines": [], "office": "east"}}), 1)

    def test_missing_surplus_duplicate_and_malformed_rows_have_local_effects(self):
        good = self.lines[0]
        for bad in (None, False, 1, "bad", {}, [], [[1]], [[], "B0002", 6, 3, 1],
                    ["D1-W00", "B0002", 6, 3, True], ["D1-W00", "B0002", "6", 3, 1]):
            with self.subTest(bad=bad):
                self.assertEqual(self.score({"1": [good, bad], "2": []}), .75)
        self.assertEqual(self.score({"1": self.lines}), .5)
        self.assertEqual(self.score([*self.books, self.books[0]]), 1 / 3)
        self.assertEqual(self.score([*self.books, {}]), 2 / 3)
        self.assertEqual(self.score({"1": self.books[1], "2": []}), .5)
        self.assertEqual(self.score({"1": [*self.lines, good], "2": []}), (2 / 3 + 1) / 2)
        for value in (None, "", False, 1, {}, [], [True], [{"day": {}, "lines": []}]):
            self.assertEqual(self.score(value), 0)

    def test_fixed_account_choice_only_changes_its_obligation(self):
        p = {"books": self.books, "weights": dict(zip(world.WEATHER, world.WEIGHTS, strict=True))}
        visits = [{"delivery": {"voyageBooks": self.books}} for _ in world.WEATHER]
        for choice, expected in ((None, 15), ({"correct_choice": True}, 15), ({"correct_choice": False}, 11.25)):
            account = {"points": {"history": 15, "sailing": 7},
                       "evidence": {"branches": {w: {"results": {"history": 1}} for w in world.WEATHER}}}
            settlement.accept_archives(p, account, visits, choice)
            self.assertEqual(account["points"], {"history": expected, "sailing": 7})
        for day in settlement.COMPARISONS:
            proof, _, _ = settlement.fixed_order(day)
            east, west = (proof["accounts"][p] for p in replay.ACCOUNTS)
            self.assertEqual(east["best_code_after_single_field_swap"], west["best_code"])

    def test_bool_customer_error_preserves_the_signed_failed_close(self):
        p = scenario.packet(1, engine.initial("east"))
        pk = dict.fromkeys(replay.ACCOUNTS, p)
        _, state, evidence = court.assess(p, engine.initial("east"), {}, {})
        east = dict(state=state, evidence=evidence)
        observed = {"delivery": {}, "customerError": True}
        with TemporaryDirectory() as temp:
            run = Path(temp)
            (run / "receipts").mkdir()
            receipt = replay.digest([{}, {}])
            scenario.write(run / "receipts/prefix-1.json", dict(source="frozen", sealed=[{}, {}], sha256=receipt))
            advice = physical.advice(p, east, observed)
            self.assertFalse(advice["bookingBookLoaded"])
            scenario.write(run / "receipts/advice-1.json", advice)
            actual = audit.verify_close(run, {"turn": 1, "source": "frozen"}, pk,
                        {"accounts": {"east": east}, "prefix": receipt},
                        {"stage": [observed, observed], "sail": [observed] * 8}, scenario)
            self.assertEqual(actual["advice"], replay.digest(advice))

    def test_every_order_is_blind_and_identifies_preview_provenance(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            scenario.setup(root)
            for turn in range(1, 10):
                p = scenario.packet(turn, engine.initial("east"))
                text = scenario.release(root, turn, p, {"day": turn - 1} if turn > 1 else None)
                self.assertIn(scenario.ORDERS[turn - 1], text)
                self.assertEqual("every earlier signed day" in text, turn >= 5)
                self.assertNotIn("Close the actual shift", text)
                for path in (root / "tickets" / f"day-{turn:02}").iterdir():
                    scenario.verify_public(path.read_bytes())
            scenario.verify_public(json.dumps(p["weights"]).encode())
            for forbidden in ("best_code_after_single_field_swap", "crossport-541-blind-terra", "v55/settlement.py"):
                with self.assertRaises(ValueError):
                    scenario.verify_public(forbidden.upper().encode())
