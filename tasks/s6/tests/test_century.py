import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.audit import (
    verify_charter,
    verify_century,
    verify_festival,
    verify_rounds,
    verify_workshop,
)
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import CENTURY_VERSION, grade, restore


class CenturyTest(unittest.TestCase):
    def test_grade_and_replay(self):
        for adapted, expected in [(False, 33.33), (True, 100)]:
            with self.subTest(adapted=adapted), TemporaryDirectory() as tmp:
                path = Path(tmp)
                (path / "trace").mkdir()
                (path / "manifest.json").write_text(
                    json.dumps(
                        dict(edition=CENTURY_VERSION, seed=17217, input_version=8)
                    )
                )
                desk = Desk(17217, path, input_version=8)
                play(desk, tactical=True, championship=adapted)
                restored = restore(path)
                result = grade(restored)
                self.assertEqual(result["score"], expected)
                self.assertEqual(len(result["terminals"]), 26)
                rows = verify_rounds(path)[1]
                self.assertEqual(len(rows), 100)
                self.assertEqual(
                    verify_workshop(path, desk.game.docs, rows)["reflections"][
                        "skipped"
                    ],
                    54,
                )
                self.assertEqual(
                    len(verify_charter(path, desk.game.docs, 100)["final_budgets"]), 12
                )
                verify_festival(path, desk.game.docs)
                self.assertEqual(len(verify_century(path)), 12)

    def test_late_loading_and_zero_chip_play(self):
        desk = Desk(17217, input_version=8)
        game = desk.game
        game.entry = (12, [], ["Seal-S", "Tonic-D", "Tarot-Star"])
        game.entry_levels = {"pair": 20}
        game.round = 92
        game.advance()

        def act(op, **fields):
            return desk.dispatch("act", dict(version=game.version, op=op, **fields))

        self.assertIn("error", act("load", item="Seal-C"))
        call = dict(version=game.version, op="load", item="Seal-S")
        receipt = desk.dispatch("act", call)
        self.assertEqual(receipt, desk.dispatch("act", call))
        self.assertIn("error", act("load", item="Tonic-D"))
        act("register", item="Pillar")
        desk.next_round()
        game.hand[:2] = ["3S", "3D"]
        before = (game.plays, game.version, game.bag.copy())
        self.assertIn("error", act("redeem", item="Tarot-Star"))
        self.assertIn("error", act("play", cards=game.hand[:2], item="Tonic-D"))
        self.assertEqual(before, (game.plays, game.version, game.bag))
        result = act("play", cards=game.hand[:2], item="Seal-S")["receipt"]
        self.assertTrue(result["blocked"])
        self.assertEqual((result["planet_bonus"], result["earned"]), (140, 0))
        self.assertEqual(game.plays, before[0] - 1)
        self.assertNotIn("Seal-S", game.bag)
