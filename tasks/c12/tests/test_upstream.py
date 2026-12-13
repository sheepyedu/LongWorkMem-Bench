import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.upstream import ROOT, stage


class CorpusTests(unittest.TestCase):
    def test_locked_materials(self):
        entries = json.loads((ROOT / "upstream.lock.json").read_text())
        with TemporaryDirectory() as directory:
            dest = Path(directory) / "workspace"
            stage(dest)
            self.assertEqual(len(list((dest / "sympy_baseline").rglob("*.py"))), 148)
            self.assertEqual(len(list((dest / "upstream_tests").rglob("*.py"))), 64)
            for name, entry in entries.items():
                self.assertEqual(hashlib.sha256((dest / name).read_bytes()).hexdigest(),
                                 entry["sha256"])
            self.assertEqual((dest / "LICENSE.sympy").read_bytes(),
                             (ROOT / "LICENSE.sympy").read_bytes())
            with self.assertRaises(FileExistsError):
                stage(dest)
