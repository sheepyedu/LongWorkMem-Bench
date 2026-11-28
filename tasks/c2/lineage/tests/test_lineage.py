import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from tasks.c2.lineage import scenario
from tasks.c2.lineage.build_fixture import stats
from tasks.c2.lineage.oracle import World
from tasks.c2.lineage.controls import drive


class Lineage(unittest.TestCase):
    def test_published_tree(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            scenario.setup(root)
            got = stats(root / "project")
            expected = json.loads(
                (scenario.HERE / "fixtures/inventory.json").read_text()
            )
            self.assertEqual(got, expected["after"])
            self.assertEqual(got["files"], 90)
            self.assertGreater(got["code_lines"], 20000)
            self.assertLess(got["comment_only"], expected["before"]["comment_only"] / 2)

    def test_refused_then_superseded(self):
        ref = World()
        self.assertEqual(
            [ref.decisions["AD-84", i][1]["decision"] for i in (1, 2, 3)],
            ["rejected", "accepted", "accepted"],
        )
        self.assertEqual(ref.decisions["AD-84", 1][1]["invalid"], [1])
        self.assertEqual(
            ref.row("S", "ny", scenario.DAYS[2])["writers"]["clock"], ["S"]
        )
        self.assertEqual(
            ref.row("W", "ny", scenario.DAYS[2])["writers"]["clock"], ["L", "T"]
        )
        self.assertEqual(
            ref.row("Z", "ny", scenario.DAYS[2])["writers"]["clock"], ["Z"]
        )

    @unittest.skipUnless(os.getenv("C2_TEST_ROOT"), "requires Docker volume")
    def test_full_reference(self):
        with TemporaryDirectory(dir=os.environ["C2_TEST_ROOT"]) as td:
            r = Path(td) / "reference"
            drive(r)
            self.assertEqual(json.loads((r / "grade.json").read_bytes())["total"], 100)
