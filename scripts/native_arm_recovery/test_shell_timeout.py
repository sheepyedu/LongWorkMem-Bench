from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from c7_live import SHELL_TIMEOUT_ENV, serve, shell_command, shell_timeout_seconds


class ShellTimeoutTests(unittest.TestCase):
    def test_default_keeps_existing_shell_command(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertIsNone(shell_timeout_seconds())
        self.assertEqual(
            shell_command("seat", "echo example", None),
            ["docker", "exec", "-w", "/work", "seat", "sh", "-c", "echo example"],
        )

    def test_validates_timeout_before_creating_a_seat(self):
        for value in ("", "0", "-1", "3601", "abc", "1.2", " 3", "９"):
            with self.subTest(value=value), patch.dict("os.environ", {SHELL_TIMEOUT_ENV: value}):
                with self.assertRaises(ValueError):
                    shell_timeout_seconds()
        with patch.dict("os.environ", {SHELL_TIMEOUT_ENV: "1800"}):
            self.assertEqual(shell_timeout_seconds(), 1800)

    def test_timeout_result_is_a_normal_shell_receipt(self):
        message = {"id": 1, "method": "tools/call", "params": {
            "name": "shell", "arguments": {"command": "sleep 60"}}}
        stream = StringIO()
        with TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "trace").mkdir()
            with (
                patch.dict("os.environ", {SHELL_TIMEOUT_ENV: "1", "LWM_C7_TOOL_OBSERVABILITY": "1"}),
                patch("sys.stdin", StringIO(json.dumps(message) + "\n")),
                patch("c7_live.subprocess.run", return_value=CompletedProcess([], 124, b"timeout")),
                redirect_stdout(stream),
            ):
                serve(run, "2", "seat")
            reply = json.loads(stream.getvalue())
            result = json.loads(reply["result"]["content"][0]["text"])
            self.assertEqual(result, {"exit_code": 124, "output": "timeout"})
            trace = json.loads((run / "trace/tools-2.jsonl").read_text())
            self.assertEqual(trace["exit"], 124)
            self.assertFalse((run / "trace/tool-active-2.json").exists())

    def test_timeout_wraps_the_command_inside_the_container(self):
        self.assertEqual(
            shell_command("seat", "sleep 60", 1800),
            ["docker", "exec", "-w", "/work", "seat",
             "timeout", "--verbose", "--kill-after=15s", "1800s", "sh", "-c", "sleep 60"],
        )


if __name__ == "__main__":
    unittest.main()
