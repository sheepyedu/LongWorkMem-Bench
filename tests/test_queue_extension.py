import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from scripts import queue_extension as ext


class QueueExtension(unittest.TestCase):
    def test_competing_workers_each_claim_a_unique_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ext.TASK).mkdir()
            for i in range(1, 17):
                ext.batch.save(root / ext.TASK / f"{i:02}.json", {"status": "queued"})
            with ThreadPoolExecutor(max_workers=16) as pool:
                slots = list(pool.map(lambda i: ext.claim(root, str(i)), range(48)))
            self.assertEqual(
                sorted(s.name for s in slots if s), [f"{i:02}" for i in range(1, 17)]
            )
            self.assertEqual(slots.count(None), 32)

    def test_extension_does_not_recursively_defer_itself(self):
        with patch.object(
            ext.batch, "read", side_effect=AssertionError("unexpected queue access")
        ):
            ext.before_session(ext.TASK, Path("/tmp/unused"))

    def test_failed_extension_releases_borrowed_seat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ext.TASK).mkdir()
            ext.batch.save(root / ext.TASK / "01.json", {"status": "queued"})
            ext.batch.save(
                root / "extension-w2.json",
                {"source": tmp, "revision": "fixture", "gate": tmp},
            )
            with patch.object(
                ext.subprocess, "run", side_effect=OSError("startup failed")
            ):
                ext.before_session("w1", root / "w1/01")
            state = json.loads((root / ext.TASK / "01.json").read_bytes())
            self.assertEqual(state["status"], "failed")
            self.assertEqual(state["sessionOwner"], "W1/1")
