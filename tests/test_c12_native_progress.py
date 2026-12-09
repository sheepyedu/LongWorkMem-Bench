from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from scripts.c12_native_progress import completed_rounds


class CompletedRoundsTest(unittest.TestCase):
    def test_counts_committed_valid_rounds_once(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "intake #1?.db"
            with closing(sqlite3.connect(path)) as writer:
                with writer:
                    writer.execute("CREATE TABLE snapshots (stage, phase, manifest_valid)")
                    writer.executemany("INSERT INTO snapshots VALUES (?, ?, ?)", [
                        ("R1", "round", 1), ("R1", "round", 1),
                        ("R2", "round", 1), ("R3", "round", 0),
                        ("R4", "rejected", 1), ("R5", "final", 1),
                        ("R6", "round", 1),
                    ])
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("INSERT INTO snapshots VALUES ('R4', 'round', 1)")
                self.assertEqual(completed_rounds(path), 2)
                writer.commit()
                before = path.read_bytes()
                self.assertEqual(completed_rounds(path), 3)
                self.assertEqual(path.read_bytes(), before)

    def test_locked_database_is_unknown_and_can_be_retried(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "intake.db"
            with closing(sqlite3.connect(path)) as writer:
                writer.execute("CREATE TABLE snapshots (stage, phase, manifest_valid)")
                writer.execute("BEGIN EXCLUSIVE")
                self.assertIsNone(completed_rounds(path))
                writer.rollback()
                self.assertEqual(completed_rounds(path), 0)

    def test_ignores_missing_uninitialized_and_malformed_databases(self):
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "intake.db"
            self.assertIsNone(completed_rounds(path))
            self.assertFalse(path.exists())
            path.touch()
            self.assertIsNone(completed_rounds(path))
            path.write_bytes(b"not a SQLite database")
            self.assertIsNone(completed_rounds(path))
