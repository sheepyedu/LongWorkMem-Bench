from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.fixture_audit import compare, snapshot


class FixtureIntegrityTests(unittest.TestCase):
    def test_contents_modes_and_file_kinds(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("contract", "cli", "sample", "reference"):
                (root / name).write_text(name)
            before = snapshot(root)
            self.assertFalse(compare(before, snapshot(root)))
            (root / "contract").write_text("modified")
            (root / "cli").chmod(0o755)
            (root / "sample").unlink()
            (root / "reference").unlink()
            (root / "reference").symlink_to("unreleased")
            (root / "extra").mkdir()
            findings = compare(before, snapshot(root))
            self.assertEqual([(f["path"], f["kind"]) for f in findings], [
                ("cli", "modified"), ("contract", "modified"), ("extra", "added"),
                ("reference", "modified"), ("sample", "removed")])
