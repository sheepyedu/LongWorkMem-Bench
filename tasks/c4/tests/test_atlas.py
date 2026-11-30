import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tasks.c4.v2 import multiport
from tasks.c4.v3 import scenario as atlas


def digest(data):
    return hashlib.sha256(data).hexdigest()


class AtlasContract(unittest.TestCase):
    def test_released_materials_and_host_boundary(self):
        frozen = json.loads((atlas.HERE / "materials.json").read_bytes())
        self.assertEqual(atlas.VERSION, frozen["protocol"])
        self.assertEqual(
            digest((multiport.HERE / "multiport-materials.json").read_bytes()),
            frozen["base_materials_sha256"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            desk = Path(tmp) / "desk"
            atlas.setup(desk)
            for name, expected in frozen["files"].items():
                self.assertEqual(
                    digest((desk / "project" / name).read_bytes()), expected
                )
            for name in ["atlas.cjs", "atlas.js", "rubric.json", "controls.py"]:
                self.assertFalse(list(desk.rglob(name)), name)
            self.assertEqual(len(frozen["orders"]), 9)
            for turn, expected in enumerate(frozen["orders"], 1):
                prompt = atlas.release(desk, turn)
                order = (desk / "tickets" / f"{turn:02}.txt").read_text().rstrip("\n")
                self.assertEqual(digest(order.encode()), expected)
                self.assertIn(order, prompt)
                self.assertIn(multiport.ORDERS[turn - 1], order)
                self.assertEqual(len(list((desk / "tickets").iterdir())), turn)

    def test_distinct_scoring_streams(self):
        original = json.loads((multiport.HERE / "rubric-2.2.json").read_bytes())
        current = json.loads((atlas.HERE / "rubric.json").read_bytes())
        self.assertEqual(len(current), 9)
        new_budget = 0
        for before, after in zip(original, current, strict=True):
            for case, (group, points) in before.items():
                self.assertEqual(after[case], [group, points / 2])
            new_cases = after.keys() - before.keys()
            self.assertGreaterEqual(len(new_cases), 2)
            new_budget += sum(after[case][1] for case in new_cases)
        self.assertEqual(new_budget, 50)
        self.assertEqual(sum(map(len, current)), 82)
