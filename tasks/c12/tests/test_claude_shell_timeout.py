from contextlib import contextmanager
import json
from pathlib import Path
import shlex
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from tasks.c12.host.claude_seat import SHELL_RESULT, desk


@contextmanager
def shell_rpc(root, command, *, timeout):
    address = str(root / "shell.sock")

    def call(text):
        request = {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "shell", "arguments": {"command": text}},
        }
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(15)
            client.connect(address)
            client.sendall(json.dumps(request).encode() + b"\n")
            with client.makefile("rb") as response:
                result = json.loads(response.readline())
        assert result["id"] == 1
        return result["result"]

    with socketserver.UnixStreamServer(address, desk(command, root / "terminal.jsonl", timeout=timeout)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield call
        finally:
            server.shutdown()
            worker.join()


def heartbeat_command(file):
    code = f"""
import pathlib, signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
file = pathlib.Path({str(file)!r})
deadline = time.monotonic() + 4
with file.open('w') as state:
    while time.monotonic() < deadline:
        state.write('tick\\n')
        state.flush()
        time.sleep(.02)
"""
    return "printf 'started\\n'\n/usr/bin/python3 -I -c " + shlex.quote(code) + " | cat"


@unittest.skipUnless(sys.platform.startswith("linux"), "The C12 command supervisor runs on Linux")
class ClaudeShellTimeoutTests(unittest.TestCase):
    def test_real_exit_codes_and_similar_stdout_are_preserved(self):
        with tempfile.TemporaryDirectory(prefix="c12-status-") as folder:
            root = Path(folder)
            similar = SHELL_RESULT + bytes((124, 1))
            code = f"import sys; sys.stdout.buffer.write({similar!r})"
            with shell_rpc(root, ["/usr/bin/env"], timeout=3) as shell:
                fake = shell("/usr/bin/python3 -I -c " + shlex.quote(code))
                self.assertFalse(fake["isError"])
                self.assertTrue(fake["content"][0]["text"].endswith(similar.decode()))
                self.assertEqual(len(fake["content"]), 1)
                for status in (124, 137):
                    with self.subTest(status=status):
                        result = shell(f"printf 'normal {status}\\n'\nexit {status}")
                        self.assertTrue(result["isError"])
                        self.assertTrue(result["content"][0]["text"].startswith(f"Exit {status}\n"))
                        self.assertTrue(result["content"][0]["text"].endswith(f"\nnormal {status}\n"))
                        self.assertEqual(len(result["content"]), 1)
            journal = [json.loads(row) for row in (root / "terminal.jsonl").read_text().splitlines()]
            self.assertEqual([row["returncode"] for row in journal], [0, 124, 137])
            self.assertTrue(all("timeout" not in row for row in journal))

    def test_timeout_stops_its_group_and_leaves_another_session_alive(self):
        with tempfile.TemporaryDirectory(prefix="c12-deadline-") as folder:
            root = Path(folder)
            heartbeat = root / "heartbeat"
            release = root / "peer-release"
            wait_for_release = f"while [ ! -f {shlex.quote(str(release))} ]; do sleep .05; done"
            with subprocess.Popen(["/bin/bash", "-c", wait_for_release], start_new_session=True) as peer:
                try:
                    with shell_rpc(root, ["/usr/bin/env"], timeout=.6) as shell:
                        result = shell(heartbeat_command(heartbeat))
                        self.assertTrue(result["isError"])
                        self.assertTrue(result["content"][0]["text"].startswith("Exit 124\n"))
                        self.assertTrue(result["content"][0]["text"].endswith("\nstarted\n"))
                        self.assertIn("0.6-second deadline", result["content"][1]["text"])
                        size = heartbeat.stat().st_size
                        self.assertGreater(size, 0)
                        time.sleep(.15)
                        self.assertEqual(heartbeat.stat().st_size, size)
                        self.assertIsNone(peer.poll())
                        self.assertFalse(shell("printf 'next call\\n'")["isError"])
                finally:
                    release.touch()
                    peer.wait(timeout=2)
            journal = [json.loads(row) for row in (root / "terminal.jsonl").read_text().splitlines()]
            self.assertEqual([row.get("timeout") for row in journal], ["command", None])
