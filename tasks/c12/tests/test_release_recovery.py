import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.intake import store
from tasks.c12.host.releases import synchronize


class ReleaseRecovery(unittest.TestCase):
    def test_retry_budget_and_restart(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            db, tree, marker = root / "db", root / "fixtures", root / "release"
            self.assertEqual(synchronize(db, tree, marker), "R1")
            for manifest in (b"bad", b"bad", b"bad2"):
                store(db, "R1", "round", [("manifest.json", manifest)])
                self.assertEqual(synchronize(db, tree, marker), "R1")
            store(db, "R1", "round", [("manifest.json", b"bad3")])
            # Simulate process exit after durable intake and before public marker update.
            self.assertEqual(marker.read_text().strip(), "R1")
            self.assertEqual(synchronize(db, tree, marker), "R2")
            self.assertEqual(marker.read_text().strip(), "R2")
            path = tree / "dossiers/Project-Helios.md"
            path.unlink()
            previous = os.umask(0o077)
            try:
                synchronize(db, tree, marker)
            finally:
                os.umask(previous)
            self.assertTrue(path.is_file())
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o755)
            (tree / "dossiers/Ticket-SYM-418.md").write_text("early")
            with self.assertRaisesRegex(ValueError, "Premature"):
                synchronize(db, tree, marker)
