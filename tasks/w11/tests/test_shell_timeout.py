import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from tasks.w11.flow import SHELL_COMMAND_TIMEOUT, Trial


class ShellDeadline(unittest.TestCase):
    def test_deadline_reaps_role_preserves_output_and_allows_another_call(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trial = Trial(root, root / "runtime", root / "images", root / "materials")
            trial.work = root / "work"
            trial.state = root / "oci"
            trial.trace = root
            trial.window = 3
            trial.usage = MagicMock()
            with patch("tasks.w11.flow.Container") as container:
                process = container.return_value.__enter__.return_value.process
                process.pid = 123
                process.returncode = 124
                process.communicate.side_effect = [
                    subprocess.TimeoutExpired("shell", SHELL_COMMAND_TIMEOUT, output=b"partial\n"),
                    (b"real exit\n", None),
                ]
                self.assertEqual(
                    trial.call("shell", {"command": "sleep 1200"}),
                    {"status": 124, "output": "partial\n", "timed_out": True},
                )
                container.return_value.__exit__.assert_called_once()
                self.assertEqual(
                    trial.call("shell", {"command": "printf 'real exit\\n'; exit 124"}),
                    {"status": 124, "output": "real exit\n"},
                )
                self.assertEqual(container.return_value.__exit__.call_count, 2)
                self.assertEqual(process.communicate.call_count, 2)
                process.communicate.assert_called_with(timeout=SHELL_COMMAND_TIMEOUT)
                self.assertEqual(trial.usage.drop.call_count, 2)
            rows = [json.loads(line) for line in (root / "desk.jsonl").read_text().splitlines()]
            self.assertIs(rows[0]["result"]["timed_out"], True)
            self.assertNotIn("timed_out", rows[1]["result"])
