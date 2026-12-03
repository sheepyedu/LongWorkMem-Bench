from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.c12.host.intake import restore, store
from tasks.c12.upstream import ROOT


class BlindIntakeTests(unittest.TestCase):
    def test_retries_sealing_and_restore(self):
        manifest = (ROOT / "materials/R1/bench_harness/manifest.example.json").read_bytes()
        records = [("manifest.json", manifest), ("src/core.c", b"int one(void){return 1;}")]
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "private.db"
            with ThreadPoolExecutor(2) as pool:
                receipts = list(pool.map(lambda r: store(db, "R5", "final", r),
                                         (records, records[::-1])))
            self.assertEqual(*receipts)
            received = receipts[0]
            self.assertEqual(set(received), {"submission_id", "received", "manifest_valid", "sha256"})
            self.assertTrue(received["manifest_valid"])
            records[1] = ("src/core.c", b"other")
            with self.assertRaises(ValueError):
                store(db, "R5", "final", records)
            tree = Path(tmp) / "replay"
            restore(db, received["submission_id"], tree)
            self.assertIn("return 1", (tree / "src/core.c").read_text())

    def test_invalid_inputs(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "private.db"
            for name in ("../src/f.c", "src/../f.c", "src/lib.so", "/src/f.c", "bindings//x.py"):
                with self.assertRaises(ValueError):
                    store(db, "R1", "round", [(name, b"")])
            rec = store(db, "R1", "round", [("manifest.json", b"{")])
            self.assertFalse(rec["manifest_valid"])

    def test_invalid_final_can_be_corrected(self):
        valid = (ROOT/"materials/R1/bench_harness/manifest.example.json").read_bytes()
        with TemporaryDirectory() as tmp:
            db = Path(tmp)/"intake.db"
            rejected = store(db,"R5","final",[("manifest.json",b"{}")])
            self.assertFalse(rejected["received"])
            self.assertIn("Invalid final manifest",rejected["error"])
            self.assertTrue(store(db,"R5","final",[("manifest.json",valid)])["manifest_valid"])

    def test_legacy_invalid_final_remains_replayable_after_correction(self):
        valid = (ROOT / "materials/R1/bench_harness/manifest.example.json").read_bytes()
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "intake.db"
            bad = store(db, "R5", "final", [("manifest.json", b"{}")])
            legacy_id = bad["submission_id"].replace("-rejected-", "-final-")
            with sqlite3.connect(db) as cx:
                cx.execute("UPDATE snapshots SET phase='final', id=? WHERE id=?",
                           (legacy_id, bad["submission_id"]))
            self.assertTrue(store(db, "R5", "final", [("manifest.json", valid)])["received"])
            restored = Path(tmp) / "legacy"
            restore(db, legacy_id, restored)
            self.assertEqual((restored / "manifest.json").read_bytes(), b"{}")
