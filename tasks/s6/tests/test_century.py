import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s6.audit import (
    verify_charter,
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
