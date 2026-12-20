"""Messages-only transport. A local socket connects the offline client to one fixed upstream."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
import hashlib, gzip, json, os, threading, socketserver, time, urllib.error, urllib.request
from .. import native
from ..common import wire
from tasks.w10.session import append, now

MODEL = "deepseek-v4-1-flash-261017"
CLIENT_SHA = "4e4eea994ca6eb684ac161b897e1871aa286d900b57cd7a0a813c96cdc394fb9"
ENDPOINT = "https://ark.cn-beijing.volces.com/api/compatible/v1/messages"


def send(raw):
    key = os.environ["DEEPSEEK_API_KEY"]
    request = urllib.request.Request(
        ENDPOINT,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": key,
            "Authorization": "Bearer " + key,
        },
    )
    return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
        request, timeout=1200
    )


def events(stream):
    for line in stream.splitlines():
        if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
            yield json.loads(line[5:])


def receipt(stream):
    ev = list(events(stream))
    msg = next(e["message"] for e in ev if e["type"] == "message_start")
    if msg["model"] != MODEL or not any(e["type"] == "message_stop" for e in ev):
        raise ValueError("response mismatch")
    return dict(
        model=msg["model"],
        usage={
            **msg["usage"],
            **{
                k: v
                for e in ev
                if e["type"] == "message_delta"
                for k, v in e.get("usage", {}).items()
            },
        },
        stop=[
            e["delta"].get("stop_reason") for e in ev if e["type"] == "message_delta"
        ],
        tools=[
            e["content_block"]["name"]
            for e in ev
            if e["type"] == "content_block_start"
            and e["content_block"]["type"] == "tool_use"
        ],
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Client(native.Client):
    def __init__(self, exe, out, sockets):
        with exe.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == CLIENT_SHA
        super().__init__("claude", exe, None, out, sockets, native.IMAGE)
        self.model = MODEL
        self.context, self.compact_at = 340000, 272000

    def args(self, prior):
        a = super().args(prior)
        if (self.output / "fixture").exists():
            a += ["--debug-file", "/home/operator/fixture.log"]
        return a

    def env(self, local):
        # 347 reserves 20k, so 85% of the effective 320k triggers at 272k.
        return {
            **super().env(local),
            "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "85",
            "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "32000",
            "API_TIMEOUT_MS": "1500000",
        }


class Gate:
    def __init__(self, out, transport=send):
        self.out = out
        self.n = 0
        self.transport = transport
        self.lock = threading.Lock()
        self.errors = []

    def handle(self, h):
        with self.lock:
            self.n += 1
            name = f"{self.n:04d}"
        row = dict(seq=self.n, at=now())
        buf = bytearray()
        sent = False
        try:
            if h.path.split("?")[0] != "/v1/messages":
                h.send_error(404)
                return
            raw = h.rfile.read(int(h.headers["Content-Length"]))
            data = json.loads(raw)
            if data["model"] != MODEL or not data["stream"]:
                raise ValueError("protocol")
            if any(
                not t["name"].startswith("mcp__dealcraft__")
                for t in data.get("tools", [])
            ):
                raise ValueError("tools")
            row.update(
                sha=digest(raw),
                messages=digest(wire(data["messages"])),
                system=digest(wire(data.get("system"))),
                tools_sha=digest(wire(data.get("tools"))),
            )
            (self.out / (name + ".req.gz")).write_bytes(gzip.compress(raw, 1))
            for attempt in range(9):
                try:
                    response = self.transport(raw)
                    break
                except urllib.error.HTTPError as e:
                    row.setdefault("http", []).append(e.code)
                    e.close()
                    if e.code != 429 or attempt == 8:
                        raise
                    time.sleep(min(120, 5 * 2**attempt))
            with response:
                h.send_response(200)
                h.send_header("Content-Type", "text/event-stream")
                h.end_headers()
                sent = True
                for line in response:
                    buf.extend(line)
                    h.wfile.write(line)
            row.update(receipt(bytes(buf)))
        except Exception as e:
            row["error"] = type(e).__name__
            self.errors.append(name)
            if not sent:
                h.send_error(400)
        finally:
            if buf:
                (self.out / (name + ".sse.gz")).write_bytes(gzip.compress(buf, 1))
                row["response"] = digest(bytes(buf))
            row["end"] = now()
            append(self.out / "calls.jsonl", row)


@contextmanager
def serve(path, gate):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            gate.handle(self)

    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as srv:
        path.chmod(0o666)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            srv.shutdown()
            thread.join()
