from contextlib import redirect_stdout
from io import StringIO
import json
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
from shlex import quote
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


LIVE = Path(__file__).resolve().parents[1] / "tasks/c7/agent-run/live.py"
SPEC = spec_from_file_location("c7_live", LIVE)
live = module_from_spec(SPEC)
SPEC.loader.exec_module(live)


class ShellWatchdogTest(unittest.TestCase):
    def invoke(self, command):
        return subprocess.run(
            [sys.executable, "-c", live.SHELL_WATCHDOG, "1", command],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=10,
        )

    def test_opt_out_preserves_existing_docker_command(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(live.subprocess, "run") as run:
            self.assertEqual(live._shell_timeout_seconds(), 0)
            live._run_shell("fixture-desk", "printf ok", 0)
        run.assert_called_once_with(
            ["docker", "exec", "--user", "65534:65534", "-w", "/work", "fixture-desk",
             "setpriv", "--no-new-privs", "sh", "-c", "printf ok"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )

    def test_timeout_validation(self):
        for value in ("", "-1", "2.5", " 3", "９", "2147484"):
            with self.subTest(value=value), patch.dict(os.environ, {live.SHELL_TIMEOUT_ENV: value}):
                with self.assertRaisesRegex(ValueError, live.SHELL_TIMEOUT_ENV):
                    live._shell_timeout_seconds()
        for value in (0, 1, 1800, 2640):
            with self.subTest(value=value), patch.dict(os.environ, {live.SHELL_TIMEOUT_ENV: str(value)}):
                self.assertEqual(live._shell_timeout_seconds(), value)

    def test_timeout_is_an_mcp_receipt_and_next_command_still_runs(self):
        calls = [{"id": 1, "method": "tools/list"}]
        for command in ("sleep 60", "echo ok"):
            calls.append({"id": len(calls) + 1, "method": "tools/call", "params": {
                "name": "shell", "arguments": {"command": command}}})
        stdin = StringIO("".join(json.dumps(call) + "\n" for call in calls))
        stdout = StringIO()
        results = [subprocess.CompletedProcess([], 124, b"partial"), subprocess.CompletedProcess([], 0, b"ok")]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {live.SHELL_TIMEOUT_ENV: "1"}),
            patch("sys.stdin", stdin),
            patch.object(live.subprocess, "run", side_effect=results) as run,
            redirect_stdout(stdout),
        ):
            folder = Path(tmp)
            (folder/"trace").mkdir()
            live.serve(folder, "1", "fixture")
            log = (folder/"trace/tools-1.jsonl").read_text().splitlines()
        replies = [json.loads(line)["result"] for line in stdout.getvalue().splitlines()]
        self.assertIn("time out after 1", replies[0]["tools"][0]["description"])
        self.assertEqual([json.loads(r["content"][0]["text"]) for r in replies[1:]],
                         [{"exit_code": 124, "output": "partial"}, {"exit_code": 0, "output": "ok"}])
        self.assertEqual([json.loads(row)["exit"] for row in log], [124, 0])
        for call in run.call_args_list:
            command = call.args[0]
            self.assertIn("fixture", command)
            self.assertEqual(command[-3:-1], [live.SHELL_WATCHDOG, "1"])

    def test_enabled_command_keeps_output_nonzero_status_and_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "kept"
            result = self.invoke(
                f"printf state > {quote(str(marker))}; printf 'stdout\\n'; printf 'stderr\\n' >&2; exit 9"
            )
            self.assertEqual(result.returncode, 9)
            self.assertEqual(result.stdout, "stdout\nstderr\n")
            self.assertEqual(marker.read_text(), "state")

    def test_cpu_spin_times_out_and_preserves_partial_output(self):
        result = self.invoke("printf 'began\\n'; while :; do :; done")
        self.assertEqual(result.returncode, 124)
        self.assertEqual(result.stdout, "began\n\n[rank shell timed out after 1 seconds]\n")

    @unittest.skipUnless(Path("/proc/self/stat").is_file(), "Linux process state required")
    def test_group_cleanup_when_exited_shell_leaves_child_pipe_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "pid"
            child = "import time; time.sleep(300)"
            started = time.monotonic()
            result = self.invoke(
                f"{quote(sys.executable)} -c {quote(child)} & echo $! > {quote(str(marker))}; exit 0"
            )
            self.assertEqual(result.returncode, 124)
            self.assertLess(time.monotonic() - started, 10)
            pid = int(marker.read_text())
            proc = Path("/proc") / str(pid) / "stat"
            try:
                stat = proc.read_text()
            except FileNotFoundError:
                return
            # A zombie has already exited and cannot keep the command pipe open.
            self.assertEqual(stat.rsplit(") ", 1)[1].split()[0], "Z")


if __name__ == "__main__":
    unittest.main()
