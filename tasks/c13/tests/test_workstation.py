from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from tasks.c13.workstation import COUNTS, EXTENSIONS, PASSES, release, scope, stats
from tasks.protocol import C13_LEGACY_MATERIAL,C13_PREVIOUS_MATERIAL


class WorkstationTests(unittest.TestCase):
    def test_inventory_and_contract(self):
        all_files={}
        for i,n in enumerate(COUNTS,1):
            files=release(i)
            self.assertEqual(len(files),n)
            self.assertFalse(all_files.keys() & files.keys())
            all_files.update(files)
        self.assertEqual(len(all_files),260)
        first=release(1)
        classes=Counter(p.split("/")[0] for p in first)
        self.assertEqual([classes[n] for n in ("sqlglot_baseline","upstream_tests","legacy_plugins","dossiers")],[76,42,16,28])
        self.assertFalse(any(k.startswith("inbox/") for k in first))
        manifest=json.loads(first["scope_manifest.json"])
        self.assertEqual(len(manifest["upstream"]["dialects"])+len(EXTENSIONS),32)
        self.assertEqual(len(PASSES),15)
        for marker in (b"BandScore", b"g_corr",b"total_score",b"95.0",b"L4 reference"):
            self.assertNotIn(marker,first["TASK_CONTRACT.md"]+first["scope_manifest.json"])
        for name in manifest["writable"]:
            self.assertIn(name.encode(),first["TASK_CONTRACT.md"])
        self.assertEqual(manifest["feedback_mode"],"blind")
        self.assertEqual(manifest["participant_network"],"offline")
        self.assertIn(manifest["r1_frontend_check"],first)

    def test_releases(self):
        for stage in (2,3,5):
            self.assertEqual(release(stage),release(stage,material=C13_LEGACY_MATERIAL))
        notice="inbox/R4/notice-01.md"
        older=release(4,material=C13_PREVIOUS_MATERIAL)
        self.assertEqual(older,release(4,material=C13_LEGACY_MATERIAL))
        self.assertEqual({k:v for k,v in release(4).items() if k!=notice},older)
        self.assertIn(b"zero or missing denominator yields SQL NULL",release(4)[notice])
        self.assertEqual(len(json.loads(release(2)["inbox/R2/cache-deliveries.json"])),30)
        self.assertNotIn("inbox/R4/warehouse_policy.py",release(2))
        self.assertTrue(any(p.endswith("warehouse_policy.py") for p in release(4)))
        self.assertEqual(sorted(len(v.splitlines()) for k,v in release(5).items() if "production-" in k),
                         [1500,1600,1700,1800,1900,2000])
