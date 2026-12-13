"""D1 preview receipts through the creation desk and the local Messages gateway."""

import base64
from contextlib import nullcontext
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.creation import desk, live
from tasks.creation.audit import _claude_receipts, _value_hash
from tasks.creation.run import prepare
from tasks.w1.gateway import Gateway


PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
IMAGE = dict(type="image", mimeType="image/png", data=PNG)
ARGS = {"view": 0}
NAME = "mcp__creation__read_preview"


class Preview(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / "d1-preview"
        runtime = dict(harness="claude-code", model="fixture-test", request_cap=3)
        self.manifest = prepare(self.run_dir, "d1", dict(mode="progressive", images=True), runtime)
        desk.release(self.run_dir, self.manifest)
        self.image = self.run_dir / "work/previews/inspect-256/view-00.png"
        self.image.parent.mkdir()
        self.image.write_bytes(base64.b64decode(PNG))

    def test_mcp_returns_png_and_retains_manual_path(self):
        request = dict(jsonrpc="2.0", id=1, method="tools/call",
                       params=dict(name="read_preview", arguments=ARGS))
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(request) + "\n")), patch("sys.stdout", output):
            live.serve(self.run_dir, "d1")
        self.assertEqual(json.loads(output.getvalue())["result"]["content"], [IMAGE])
        receipt = desk.read(self.run_dir / "trace/mcp.jsonl")
        self.assertEqual(receipt["result"], IMAGE)
        self.manifest["runtime"]["harness"] = "manual"
        desk.write(self.run_dir / "manifest.json", self.manifest)
        self.assertEqual(live.dispatch(self.run_dir, self.manifest, "read_preview", ARGS),
                         {"path": "previews/inspect-256/view-00.png"})

    @unittest.skipUnless(os.getenv("CREATION_CLAUDE_TEST"), "requires local Claude Code")
    def test_native_claude_reads_one_preview_offline(self):
        requests = []
        runtime = self.manifest["runtime"]

        def fixture(url, body):
            query = json.loads(body)
            if url.endswith("/count_tokens"):
                reply = dict(input_tokens=100)
            else:
                requests.append(query)
                call = dict(type="tool_use", id="toolu_preview", name=NAME, input=ARGS)
                first = len(requests) == 1
                reply = dict(id=f"msg_{len(requests)}", type="message", model=runtime["model"],
                             role="assistant", content=[call if first else dict(type="text", text="OK")],
                             stop_reason="tool_use" if first else "end_turn", stop_sequence=None,
                             usage=dict(input_tokens=100, output_tokens=10))
            response = io.BytesIO(json.dumps(reply).encode())
            response.status, response.headers = 200, {}
            return nullcontext(response)

        env = dict(CREATION_NATIVE_MESSAGES="1", CREATION_UPSTREAM_KEY="fixture",
                   CREATION_UPSTREAM_URL="http://127.0.0.1:9/v1/chat/completions")
        with patch.dict(os.environ, env), patch.object(Gateway, "native_request", side_effect=fixture):
            with live.claude(self.run_dir, self.manifest, {}) as turn:
                session = turn(1, "Inspect preview 0.")["session"]
        self.assertEqual(len(requests), 2)
        self.assertEqual(json.dumps(requests[-1]["messages"]).count(PNG), 1)
        trace = self.run_dir / "trace"
        events = [json.loads(row) for row in (trace / "turn-1.jsonl").read_text().splitlines()]
        specs = [tool["name"] for tool in runtime["tool_specs"]]
        native, _ = _claude_receipts(events, session, runtime["model"], specs)
        receipt = desk.read(trace / "mcp.jsonl")
        self.assertEqual(receipt["result"], IMAGE)
        self.assertEqual(native, {_value_hash(("read_preview", ARGS, IMAGE)): 1})
