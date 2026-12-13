from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path

from host.stage_evidence import delivered_evidence


class IssuedCitations(unittest.TestCase):
    def test_only_real_issued_paths_resolve_to_the_same_record(self):
        with tempfile.TemporaryDirectory() as temp, closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE actions(stage, kind, result)")
            root = Path(temp)
            path = root / "inbox/r3/handoff-046.md"
            path.parent.mkdir(parents=True)
            path.write_text("Issued witness")
            ref = {"stage": 3, "source": "night desk", "signal": "original-handoffs",
                   "supports": ["cross-owner-wait-cycle"]}
            evidence = delivered_evidence(db, {path.name: ref}, root)
            for key in [path.name, "inbox/r3/"+path.name, "/work/inbox/r3/"+path.name, "./inbox/r3/"+path.name]:
                self.assertEqual(evidence[key], ref)
            for key in ["inbox/r4/"+path.name, "/host/"+path.name, "/work/../"+path.name]:
                self.assertNotIn(key, evidence)
