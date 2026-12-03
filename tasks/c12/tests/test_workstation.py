import tempfile
import unittest
from pathlib import Path

from tasks.c12.workstation import COUNTS, assemble, inventory


class WorkstationTests(unittest.TestCase):
    def test_physical_release_boundary_and_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "first"
            final = Path(tmp) / "final"
            start = assemble(first, "R1")
            reports = assemble(final, "R5")
            self.assertEqual(start["R1"], reports["R1"])
            self.assertEqual({k: v["files"] for k, v in reports.items()}, COUNTS)
            self.assertEqual(reports["R5"], inventory(final))
            self.assertFalse((first / "dossiers/Ticket-SYM-418.md").exists())
            self.assertFalse((first / "examples").exists())
            self.assertTrue((final / "examples/ledger-reading.scbin").is_file())
            self.assertTrue((final / "bench_harness/sym-cli").stat().st_mode & 0o111)
            with self.assertRaises(FileExistsError):
                assemble(first, "R2")
