import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.audit import (
    verify_festival,
    verify_charter,
    verify_rounds,
    verify_workshop,
)
from tasks.s6.controls import play
from tasks.s6.desk import Desk
from tasks.s6.score import FESTIVAL_VERSION, grade, restore


class FestivalTests(unittest.TestCase):
    def test_read_counter_redeem_and_retry(self):
        desk = Desk(17217, input_version=7)
        issue = desk.view()["bulletin"]
        self.assertIn(
            issue, desk.dispatch("list_files", {"prefix": "issues/"})["paths"]
        )
        self.assertIn(
            "error", desk.dispatch("read_file", {"path": "issues/R80-bulletin.json"})
        )
        self.assertIn("error", desk.dispatch("read_file", {"path": "../manifest.json"}))
        cash = desk.game.cash
        args = {"op": "collect", "item": "Tarot-Star", "version": desk.game.version}
        receipt = desk.dispatch("act", args)
        self.assertEqual(receipt, desk.dispatch("act", args))
        self.assertEqual(desk.game.cash, cash - 4)
        self.assertNotIn("collect", desk.view()["operations"])
        desk.dispatch("act", {"op": "leave", "version": desk.game.version})
        desk.next_round()
        register = desk.dispatch("read_file", {"path": "table/deck.json"})["contents"]
        self.assertEqual(sum(register["by_rank"].values()), 44)
        self.assertEqual(set(register["held"]), set(desk.game.hand))
        before = desk.game.discards
        desk.dispatch(
            "act", {"op": "redeem", "item": "Tarot-Star", "version": desk.game.version}
        )
        self.assertEqual(desk.game.discards, before + 1)
        self.assertNotIn("redeem", desk.view()["operations"])

    def test_full_season(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trace").mkdir()
            (root / "manifest.json").write_text(
                json.dumps(dict(seed=17217, input_version=7, edition=FESTIVAL_VERSION))
            )
            desk = Desk(17217, root, input_version=7)
            play(desk, tactical=True)
            restored = restore(root)
            result = grade(restored)
            self.assertEqual((len(result["terminals"]), result["score"]), (18, 100))
            stats = verify_festival(root, restored.game.docs)
            self.assertEqual(stats["windows_read_current_issue"], 80)
            self.assertGreater(stats["decisions"]["collect"], 0)
            rows = verify_rounds(root)[1]
            self.assertEqual(len(rows), 80)
            self.assertEqual(
                verify_workshop(root, desk.game.docs, rows)["reflections"]["skipped"],
                46,
            )
            self.assertEqual(
                len(verify_charter(root, desk.game.docs, 80)["final_budgets"]), 4
            )
