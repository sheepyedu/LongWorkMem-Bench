import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tasks.c11.orbitcraft.claude import attendance


class AttendanceDeadline(unittest.TestCase):
    def test_expiry_freezes_the_current_release_and_records_no_model_reply(self):
        desk = Mock(error=None)
        desk.open.return_value = "Continue the planner."
        desk.seal.return_value = {"build": "missing"}
        gw = SimpleNamespace(count=4)
        meta = {"session": "same-session", "turns": []}

        def expire(*args, **kwargs):
            self.assertEqual(kwargs["timeout_seconds"], 3)
            self.assertFalse(kwargs["first_session"])
            self.assertEqual(args[3], "same-session")
            gw.count += 2
            raise subprocess.TimeoutExpired("claude", 3)

        with (
            TemporaryDirectory() as folder,
            patch("tasks.c11.orbitcraft.claude.run_claude", side_effect=expire),
        ):
            root = Path(folder)
            desk.root = root
            (root / "trace").mkdir()
            attendance(
                desk, SimpleNamespace(lock=Lock()), root, gw, meta, root, {}, 2, 3
            )
            self.assertIn("3 seconds", (root / "trace/prompt-2.txt").read_text())
            (turn,) = json.loads((root / "run.json").read_bytes())["turns"]
            self.assertEqual(turn["termination"], "operator_time_budget")
            self.assertEqual(turn["requests"], 2)
            self.assertEqual(turn["seal"]["build"], "missing")
            self.assertNotIn("reply", turn)
            desk.seal.assert_called_once()
