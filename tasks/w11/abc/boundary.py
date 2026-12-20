"""Offline CLI threshold probe. Synthetic provider usage, real native compaction."""

import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .gateway import encode

MODEL = "deepseek-v4-1-flash-261017"
ENV = {
    "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "340000",
    "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "85",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_AUTOUPDATER": "1",
    "ANTHROPIC_MODEL": MODEL,
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": MODEL,
    "ANTHROPIC_DEFAULT_OPUS_MODEL": MODEL,
    "ANTHROPIC_DEFAULT_SONNET_MODEL": MODEL,
    "ENABLE_TOOL_SEARCH": "false",
}


def _messages(call, phase):
    yield (
        "message_start",
        {
            "message": {
                "id": f"msg_fake_{phase}",
                "type": "message",
                "role": "assistant",
                "model": "deepseek-v4-1-flash-261017",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 100, "output_tokens": 1},
            }
        },
    )
    if call:
        tool, arguments = call
        yield (
            "content_block_start",
            {
                "index": 0,
                "content_block": {
                    "type": "tool_use",
                    "name": tool,
                    "id": f"toolu_fake_{phase}",
                    "input": {},
                },
            },
        )
        yield (
            "content_block_delta",
            {
                "index": 0,
                "delta": {
                    "type": "input_json_delta",
                    "partial_json": json.dumps(arguments),
                },
            },
        )
    else:
        yield (
            "content_block_start",
            {"index": 0, "content_block": {"type": "text", "text": ""}},
        )
        yield (
            "content_block_delta",
            {
                "index": 0,
                "delta": {"type": "text_delta", "text": "Offline round complete."},
            },
        )
    yield "content_block_stop", {"index": 0}
    yield (
        "message_delta",
        {
            "delta": {
                "stop_reason": "tool_use" if call else "end_turn",
                "stop_sequence": None,
            },
            "usage": {"output_tokens": 20},
        },
    )
    yield "message_stop", {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        srv = self.server
        srv.calls.append((data.get("model"), str(data.get("messages", [])[-1])[:100]))
        count = len(srv.calls)
        out = b""
        for kind, fields in _messages(None, count):
            if kind == "message_start":
                fields["message"].update(
                    model=MODEL,
                    usage={
                        "input_tokens": srv.tokens - 20 if count == 4 else 100,
                        "output_tokens": 1,
                    },
                )
            out += (
                f"event: {kind}\ndata: ".encode()
                + encode({"type": kind, **fields})
                + b"\n"
            )
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def check(exe, tokens):
    with (
        tempfile.TemporaryDirectory() as temp,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv,
    ):
        srv.tokens = tokens
        srv.calls = []
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        env = dict(
            ENV,
            PATH=os.environ["PATH"],
            HOME=temp,
            ANTHROPIC_AUTH_TOKEN="local-fixture",
            ANTHROPIC_BASE_URL=f"http://127.0.0.1:{srv.server_port}",
        )
        args = [
            str(exe),
            "--bare",
            "-p",
            "--verbose",
            "--debug-file",
            temp + "/debug",
            "--output-format",
            "stream-json",
            "--tools",
            "",
            "--model",
            MODEL,
            "--setting-sources",
            "",
        ]
        events = []
        for i in range(5):
            res = subprocess.run(
                args,
                input=("x " * 3000 if i < 4 else "x"),
                text=True,
                capture_output=True,
                env=env,
                cwd=temp,
                timeout=50,
            )
            if res.returncode:
                raise RuntimeError(res.stderr[-400:], res.stdout[-500:])
            e = [json.loads(line) for line in res.stdout.splitlines()]
            if not i:
                args += ["--resume", e[-1]["session_id"]]
            events += e
        srv.shutdown()
        debug = Path(temp, "debug").read_text()
        return dict(
            usage=tokens,
            calls=srv.calls,
            debug=[
                line.split("autocompact:")[-1]
                for line in debug.splitlines()
                if "autocompact:" in line or "compact]" in line
            ][-25:],
            boundaries=[
                e.get("compact_metadata")
                for e in events
                if e.get("subtype") == "compact_boundary"
            ],
        )


if __name__ == "__main__":
    import sys

    for i in [271999, 272000]:
        print(json.dumps(check(sys.argv[1], i)), flush=True)
