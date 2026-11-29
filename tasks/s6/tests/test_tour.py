import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.audit import verify_charter, verify_rounds
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import TOUR_VERSION, grade, restore


class TourTests(unittest.TestCase):
    def test_full_tour_replay(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            (root / "trace").mkdir()
            (root / "manifest.json").write_text(
                json.dumps(dict(edition=TOUR_VERSION, input_version=4, seed=17217))
            )
            desk = Desk(17217, root, input_version=4)
            play(desk, tactical=True)
            result = grade(restore(root))
            self.assertEqual(result["score"], 100)
            self.assertEqual(len(result["terminals"]), 12)
            self.assertEqual(len(desk.view()["season_record"]), 28)
            self.assertEqual(len(verify_rounds(root)[1]), 48)
            charter = verify_charter(root, desk.game.docs)
            self.assertEqual(charter["signed"], "West")
            self.assertEqual(charter["exercised"], desk.game.voucher)

    def test_delayed_suit_changes_only_covered_finals(self):
        scenes = []
        for choice in ("correct", "wrong-suit"):
            desk = Desk(17219, input_version=4)
            play(desk, charter=choice)
            scenes.append(desk)
        valid, wrong = scenes
        self.assertTrue(valid.game.voucher)
        self.assertFalse(wrong.game.voucher)
        self.assertEqual(grade(valid)["score"] - grade(wrong)["score"], 20)
        self.assertEqual(valid.game.results[:-4], wrong.game.results[:-4])
        for i in (0, 3):
            self.assertEqual(valid.game.results[-4 + i], wrong.game.results[-4 + i])

    def test_rivals_price_from_prior_exposure(self):
        bids = []
        for prior in (0, 12):
            game = Desk(17217, input_version=4).game
            while game.round < 41:
                game.advance()
            game.last_bid = prior
            if prior:
                game.rivals[0]["cards"].append("Relay-H")
            game.rivals[1]["cash"] = 25
            out = game.act("bid", amount=0)
            bids.append(out["bids"])
            self.assertEqual(
                game.rivals[1]["cash"],
                25 - (out["bids"]["Bank"] if out["winner"] == "Bank" else 0),
            )
        self.assertEqual(bids[1]["Forge"] - bids[0]["Forge"], 6)
        self.assertEqual((bids[0]["Bank"], bids[1]["Bank"]), (8, 13))
