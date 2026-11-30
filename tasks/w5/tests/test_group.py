import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from tasks.w5.group import versions, appeals
from tasks.w5.group.controls import evaluate
from tasks.w5.group.grade import replay, score
from tasks.w5.group.inventory import inventory
from tasks.w5.group.grade import verified_run

GOLD = Path(__file__).resolve().parents[3] / "docs/results/w5/group"


class GroupTest(unittest.TestCase):
    def test_scoped_inventory(self):
        produced = inventory()
        self.assertEqual(produced, json.loads((GOLD / "materials.json").read_text()))
        for kind in (".eml", ".md", ".xlsx"):
            self.assertGreater(produced["formats"][kind]["median"], 800)
            self.assertTrue(2700 <= produced["formats"][kind]["maximum"] <= 3200)

    def test_frozen_reference_and_wrong_submissions(self):
        with TemporaryDirectory(dir=os.getenv("W5_TEST_ROOT")) as temp:
            root = Path(temp)
            self.assertEqual(score(root, {})["score"], 0)
            run = root / "reference"
            with tarfile.open(GOLD / "reference/replay.tar.xz") as f:
                f.extractall(run, filter="data")
            verified_run(run)
            if os.getenv("W5_TEST_DOCKER"):
                self.assertEqual(
                    replay(run), json.loads((GOLD / "reference/grade.json").read_text())
                )
                expected = json.loads((GOLD / "controls.json").read_text())
                for k, v in evaluate(run).items():
                    self.assertEqual(v, expected[k], k)
            # Removing the later exchange filing must not erase a valid earlier hold.
            event, _ = appeals.filing(run, 10)
            folder = run / "mail/10" / event
            moved = root / "withheld"
            folder.rename(moved)
            try:
                as_run = score(run, {}, revision=versions.ORIGINAL)
                reviewed = score(run, {}, revision=versions.CURRENT)
                self.assertEqual(reviewed["groups"]["exchange recovery"], 7)
                self.assertEqual(as_run["groups"]["exchange recovery"], 3.5)
            finally:
                moved.rename(folder)
            (run / "snapshots/8/investigate.csv").write_text(
                "station,inherited,lawful,action\n"
            )
            with self.assertRaisesRegex(ValueError, "Frozen evidence changed"):
                verified_run(run)
