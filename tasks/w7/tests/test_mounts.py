import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tasks.w7.mounts import digest, verify


class SharedOfficeView(unittest.TestCase):
    def test_wait_for_withdrawal_and_release_fingerprint(self):
        entries = {"inbox/03/Work-order.md": "a" * 64}
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "trace").mkdir()
            (run / "trace/release-03.json").write_text(json.dumps(entries))
            with (
                patch(
                    "tasks.w7.mounts.shell",
                    side_effect=[
                        {"status": 75, "output": ""},
                        {"status": 0, "output": digest({})},
                        {"status": 0, "output": digest(entries)},
                    ],
                ) as invoke,
                patch("tasks.w7.mounts.time.sleep"),
            ):
                verify(run, 3, "fixture")
            self.assertEqual(invoke.call_count, 3)
            report = json.loads((run / "trace/mount-03-open.json").read_text())
            self.assertEqual([a["status"] for a in report["attempts"]], [75, 0, 0])
            self.assertEqual(report["expected"], report["attempts"][-1]["digest"])

    def test_isolation_failure_stops_immediately(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "trace").mkdir()
            (run / "trace/release-01.json").write_text("{}")
            with patch(
                "tasks.w7.mounts.shell",
                return_value={"status": 1, "output": "AssertionError"},
            ) as invoke:
                with self.assertRaisesRegex(RuntimeError, "file visibility"):
                    verify(run, 1, "fixture")
                invoke.assert_called_once()
