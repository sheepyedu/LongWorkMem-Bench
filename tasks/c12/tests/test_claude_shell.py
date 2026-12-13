import json
import os
from pathlib import Path
import shlex
import socket
import socketserver
import sys
import tempfile
import threading
import unittest

from tasks.c12.host.claude_seat import desk


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux has a single exec argument limit")
class ClaudeShellTests(unittest.TestCase):
    def test_oversized_commands_keep_the_shell_rpc_available(self):
        limit = 32 * os.sysconf("SC_PAGE_SIZE")
        # Leave room for other exec arguments and the environment on large-page kernels.
        accepted_size = min(limit - 1, os.sysconf("SC_ARG_MAX") // 2)
        with tempfile.TemporaryDirectory(prefix="c12-shell-") as directory:
            root = Path(directory)
            address = str(root / "shell.sock")
            journal = root / "terminal.jsonl"
            marker = root / "oversized-command-ran"

            def call(n, command):
                request = {
                    "jsonrpc": "2.0", "id": n, "method": "tools/call",
                    "params": {"name": "shell", "arguments": {"command": command}},
                }
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(10)
                    client.connect(address)
                    client.sendall(json.dumps(request, ensure_ascii=False).encode() + b"\n")
                    with client.makefile("rb") as response:
                        reply = json.loads(response.readline())
                self.assertEqual(reply["id"], n)
                return reply["result"]

            with socketserver.UnixStreamServer(address, desk(["/usr/bin/env"], journal)) as server:
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    prefix = "printf '%s\\n' 'before limit'\n# "
                    fitting = prefix + "x" * (accepted_size - len(prefix))
                    self.assertEqual(len(os.fsencode(fitting)), accepted_size)
                    accepted = call(1, fitting)
                    self.assertFalse(accepted["isError"])
                    self.assertTrue(accepted["content"][0]["text"].endswith("\nbefore limit\n"))

                    prefix = f"touch {shlex.quote(str(marker))}\n# "
                    ascii_limit = prefix + "x" * (limit - len(prefix))
                    self.assertEqual(len(os.fsencode(ascii_limit)), limit)
                    unicode_over_limit = prefix + "é" * (limit // 2)
                    self.assertLess(len(unicode_over_limit), limit)
                    self.assertGreater(len(os.fsencode(unicode_over_limit)), limit)
                    for n, command in enumerate((ascii_limit, unicode_over_limit), start=2):
                        with self.subTest(n=n):
                            failed = call(n, command)
                            self.assertTrue(failed["isError"])
                            self.assertIn(f"{len(os.fsencode(command))}-byte", failed["content"][0]["text"])
                    self.assertFalse(marker.exists())

                    accepted = call(4, "cat <<'END'\nsubsequent call\nEND")
                    self.assertFalse(accepted["isError"])
                    self.assertTrue(accepted["content"][0]["text"].endswith("\nsubsequent call\n"))
                finally:
                    server.shutdown()
                    worker.join()

            rows = [json.loads(line) for line in journal.read_text().splitlines()]
            self.assertEqual([row["returncode"] for row in rows], [0, 126, 126, 0])
