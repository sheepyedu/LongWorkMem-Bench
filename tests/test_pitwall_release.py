"""The redistributable master and fixed season anchors must match their release record."""

import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tasks.protocol import PUBLIC_SEED, S14_MATERIAL, S14_SCORING


class PitWallRelease(unittest.TestCase):
    def test_official_scorer_rejects_absent_or_null_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "calls.jsonl"
            journal.touch()
            terminal = journal.with_name("terminal.json")
            for seal in (None, "null", "[]"):
                with self.subTest(seal=seal):
                    if seal is not None:
                        terminal.write_text(seal)
                    run = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "tasks.s14.scoring",
                            str(journal),
                            str(journal.with_name("vault.sqlite")),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(run.returncode, 2)
                    outcome = json.loads(run.stdout)
                    self.assertEqual(outcome["status"], "unclassified")
                    self.assertIn("terminal receipt", outcome["reason"].lower())
                    self.assertIsNone(outcome["total"])

    def test_frozen_offline_material_and_calibration(self):
        root = Path(__file__).resolve().parents[1]
        release = json.loads((root / "rollout/s14/offline.json").read_text())
        master = gzip.decompress((root / "tasks/s14/material/pitwall_vault.sqlite.gz").read_bytes())
        self.assertEqual(
            (release["material"], release["scoring"], release["seed"]),
            (S14_MATERIAL, S14_SCORING, PUBLIC_SEED),
        )
        self.assertEqual(hashlib.sha256(master).hexdigest(), release["vault_sha256"])
        self.assertEqual(len(master), release["vault_bytes"])
        self.assertEqual(release["controls"]["Reference-100"]["total"], 100.00)
        self.assertTrue(all(release["controls"][n]["total"] <= 4 for n in ("Idle", "Default-1Stop")))
        self.assertEqual(len({v["head"] for v in release["controls"].values()}), 6)
