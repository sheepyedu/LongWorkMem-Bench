"""S1v2 release fingerprints, kept separate from the frozen legacy protocol."""
import hashlib
import json
from pathlib import Path
import unittest

from tasks.s1v2.pipeline import fingerprints

ROOT = Path(__file__).resolve().parents[1]


class S1v2ReleaseTests(unittest.TestCase):
    def test_public_fingerprints(self):
        frozen = json.loads((ROOT / "tests/s1v2-materials.json").read_text())
        self.assertEqual(fingerprints(), frozen)

    def test_legacy_s1_materials_unchanged(self):
        frozen = json.loads((ROOT / "tests/s1v2-materials.json").read_text())
        for name, expected in frozen["legacy_s1"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected, name)


if __name__ == "__main__":
    unittest.main()
