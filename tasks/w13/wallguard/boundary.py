"""Offline CLI threshold probe. Synthetic provider usage, real native compaction."""

import json, os, subprocess, tempfile, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .native_preflight import _messages
from .session import encode

MODEL = "deepseek-v4-1-flash-1214-261214"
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
            e = [json.loads(l) for l in res.stdout.splitlines()]
            if not i:
                args += ["--resume", e[-1]["session_id"]]
            events += e
        srv.shutdown()
        debug = Path(temp, "debug").read_text()
        return dict(
            usage=tokens,
            calls=srv.calls,
            debug=[
                l.split("autocompact:")[-1]
                for l in debug.splitlines()
                if "autocompact:" in l or "compact]" in l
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
