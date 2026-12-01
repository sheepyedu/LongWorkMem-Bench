import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w8.materials import STREAMS
from tasks.w8.v21.office import TOOLS, dispatch


class ReadRecovery(unittest.TestCase):
    def test_alias_validation_and_recovery_in_one_stdio_process(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            deck = root / "deck"
            streams = deck / "streams"
            streams.mkdir(parents=True)
            for i in range(1, len(STREAMS) + 15):
                (streams / f"{i:02}.txt").write_text(
                    "Certified minutes of the current release."
                )

            class Gateway:
                def dispatch(self, name, args):
                    if name != "read_stream":
                        raise ValueError("Bad tool request")
                    return dispatch(root, deck, 14, name, args, None)

            calls = [
                ("read_stream", "wrong-channel", 0),
                ("read_stream", "hearing", 0),
                ("read_stream", "briefing", 0),
                ("read_stream", "bulletin", 0),
                ("read_stream", "hearings", 99999),
                ("invalid_transport_op", "hearings", 0),
                ("read_stream", "hearings", 0),
            ]
            with broker(Gateway()) as (url, token):
                cfg = frozen_mcp(root, url, token, TOOLS, recover_errors=True)[
                    "mcpServers"
                ]["table"]
                q = [
                    dict(
                        jsonrpc="2.0",
                        id=i,
                        method="tools/call",
                        params=dict(name=n, arguments=dict(channel=ch, cursor=k)),
                    )
                    for i, (n, ch, k) in enumerate(calls, 1)
                ]
                proc = subprocess.run(
                    [cfg["command"], *cfg["args"]],
                    input="".join(json.dumps(r) + "\n" for r in q),
                    text=True,
                    capture_output=True,
                    check=True,
                )
            responses = [json.loads(l)["result"] for l in proc.stdout.splitlines()]
            self.assertEqual(len(responses), 7)

            def result(i):
                return json.loads(responses[i]["content"][0]["text"])

            self.assertIn("hearings", result(0)["reason"])
            for i in (1, 2, 3, 6):
                self.assertIn("Certified minutes", result(i)["page"]["text"])
            self.assertFalse(result(4)["accepted"])
            self.assertTrue(responses[5]["isError"])
            self.assertEqual(result(1), result(6))
