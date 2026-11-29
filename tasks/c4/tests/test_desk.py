import tempfile
import unittest
from pathlib import Path

from tasks.c4 import scenario as s
from tasks.c4.grade import WEIGHTS, fingerprint


class DeskTest(unittest.TestCase):
    def test_material_boundary_and_release(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "desk"
            s.setup(work)
            self.assertFalse(any((work / "tickets").iterdir()))
            self.assertGreater(len(list((work / "project/legacy").rglob("*"))), 180)
            self.assertIn("classic", s.release(work, 1))
            self.assertEqual([p.name for p in (work / "tickets").iterdir()], ["01.txt"])
            for name in ("grade.py", "inspect.cjs", "control.js", "tickets.py"):
                self.assertFalse(list(work.rglob(name)))
            self.assertEqual(
                fingerprint(work / "project"), fingerprint(work / "project")
            )
            self.assertEqual(sum(WEIGHTS.values()), 100)
