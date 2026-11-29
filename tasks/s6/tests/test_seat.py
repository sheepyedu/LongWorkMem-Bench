"""Exercise the real MCP subprocess and loopback broker without model credentials."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s4.tools import broker
from tasks.s6.desk import Desk
from tasks.s6.tools import ALLOWED


class SeatTests(unittest.TestCase):
    def test_stdio_session(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trace").mkdir()
            desk = Desk(17217, root)
            with broker(desk) as (url, token):
                req = [
                    ("initialize", {"protocolVersion": "2024-11-05"}),
                    ("tools/list", {}),
                    ("tools/call", {"name": "look", "arguments": {}}),
                    (
                        "tools/call",
                        {
                            "name": "act",
                            "arguments": {
                                "version": 1,
                                "op": "lease",
                                "item": "Relay-pair",
                            },
                        },
                    ),
                    (
                        "tools/call",
                        {
                            "name": "notes",
                            "arguments": {
                                "op": "append",
                                "revision": 0,
                                "text": "South",
                            },
                        },
                    ),
                    (
                        "tools/call",
                        {"name": "history", "arguments": {"query": "signed"}},
                    ),
                    (
                        "tools/call",
                        {"name": "inspect", "arguments": {"query": "Prism"}},
                    ),
                    ("tools/call", {"name": "director", "arguments": {}}),
                ]
                lines = [
                    json.dumps(dict(jsonrpc="2.0", id=i, method=m, params=p))
                    for i, (m, p) in enumerate(req)
                ]
                proc = subprocess.run(
                    [sys.executable, "-m", "tasks.s6.tools", url, token],
                    input="\n".join(lines) + "\n",
                    text=True,
                    capture_output=True,
                    check=True,
                    timeout=10,
                )
            replies = [json.loads(line)["result"] for line in proc.stdout.splitlines()]
            self.assertEqual(
                {"mcp__table__" + t["name"] for t in replies[1]["tools"]}, ALLOWED
            )
            data = [json.loads(r["content"][0]["text"]) for r in replies[2:]]
            self.assertEqual(data[0]["phase"], "sign")
            self.assertTrue(data[1]["state"]["closed"])
            self.assertEqual((root / "notebook.md").read_text(), "South")
            self.assertEqual(data[3]["total"], 1)
            self.assertIn("Prism-any", data[4]["catalog_trigger_effect_value"])
            self.assertIn("error", data[5])
