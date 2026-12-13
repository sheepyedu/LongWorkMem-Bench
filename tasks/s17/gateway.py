"""Fixed-endpoint host transport for the two native agents."""

from contextlib import contextmanager
import gzip
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler
import json
import re
import secrets
import socketserver
import threading
import time
from urllib.parse import urlsplit

from tasks.w1.gateway import anthropic, stream_events, translate

from .desk import append
from .protocol import TOOLS
from .scenario import digest, wire

ENDPOINTS = {
    "codex": ("https://cn.affordablerouter.com/v1", "gpt-6.1-terra", "OPENAI_API_KEY"),
    "claude": ("https://ark.cn-beijing.volces.com/api/v3", "deepseek-v4-1-flash-261017", "ARK_API_KEY"),
}
ALLOWED = frozenset("mcp__metroflow__" + name for name in TOOLS)
PREFIX = "mcp__metroflow__"
NAMESPACES = frozenset(("mcp__metroflow", "mcp__metroflow__", "mcp__metroflow_"))
LIMIT = 32 * 1024 * 1024
SECRET = re.compile(rb"(?:sk-[a-zA-Z0-9-]{32,}|ark-[a-zA-Z0-9-]{28,})")


class WireError(ValueError):
    pass


def sse(kind, fields):
    return f"event: {kind}\ndata: ".encode() + wire({"type": kind, **fields}).encode() + b"\n\n"


def read_sse(stream):
    chunks = []
    size = 0
    while line := stream.readline(LIMIT + 1):
        size += len(line)
        if size > LIMIT:
            raise WireError("One provider frame exceeded the transport limit.")
        chunks.append(line)
        if not line.rstrip(b"\r\n"):
            yield b"".join(chunks)
            chunks.clear()
            size = 0
    if chunks:
        yield b"".join(chunks) + b"\n\n"


def event_json(frame):
    data = b"\n".join(line[5:].lstrip() for line in frame.splitlines() if line.startswith(b"data:"))
    return json.loads(data) if data and data != b"[DONE]" else None


def visible_tool(name, namespace=""):
    if namespace in NAMESPACES and name in TOOLS:
        return name
    if name.startswith(PREFIX) and name[len(PREFIX):] in TOOLS:
        return name[len(PREFIX):]
    return None


def visible_schemas(tools):
    result = []
    for entrance in tools:
        name = entrance.get("name", "")
        if entrance.get("type") == "namespace" and name in NAMESPACES:
            children = []
            for child in entrance.get("tools", []):
                leaf = child.get("name")
                if leaf in TOOLS:
                    rule = TOOLS[leaf]
                    children.append({**child, "type": "function", "description": rule["description"],
                                     "parameters": rule["inputSchema"], "strict": False})
            if children:
                result.append({**entrance, "tools": children})
        elif leaf := visible_tool(name):
            rule = TOOLS[leaf]
            if "input_schema" in entrance:
                result.append({**entrance, "description": rule["description"], "input_schema": rule["inputSchema"]})
            else:
                result.append({**entrance, "type": "function", "description": rule["description"],
                               "parameters": rule["inputSchema"], "strict": False})
    return result


def assert_calls(value):
    if isinstance(value, list):
        for child in value:
            assert_calls(child)
    elif isinstance(value, dict):
        if value.get("type") in {"function_call", "custom_tool_call", "tool_use", "server_tool_use"}:
            if not visible_tool(value.get("name", ""), value.get("namespace", "")):
                raise WireError("A request selected a tool outside the participant desk.")
        for child in value.values():
            if isinstance(child, (dict, list)):
                assert_calls(child)


class Gateway:
    def __init__(self, family, root, clock, key, *, fixture=None, initial=0):
        self.family = family
        self.url, self.model, _ = ENDPOINTS[family]
        self.endpoint = urlsplit(self.url)
        self.root = root
        self.clock = clock
        self.key = key
        self.fixture = fixture
        self.local = "s17-local-" + secrets.token_hex(28)
        self.privileged_marker = b"MF17-REFEREE-ONLY-RUBRIC"
        self.reasoning = {}
        self.count = initial
        self.lock = threading.Lock()
        self.wire_path = root / "wire"
        self.wire_path.mkdir(exist_ok=True)

    def checked(self, blob):
        if self.local.encode() in blob or (self.key and self.key.encode() in blob) or SECRET.search(blob):
            raise WireError("Protected credential in a model frame.")
        if self.privileged_marker in blob:
            raise WireError("A private referee marker reached the model boundary.")
        return blob

    def archive(self, name, body):
        with gzip.open(self.wire_path / name, "wb", compresslevel=3) as file:
            file.write(self.checked(body))

    @contextmanager
    def upstream(self, suffix, body):
        connection = HTTPSConnection(self.endpoint.hostname, timeout=330)
        try:
            connection.request("POST", self.endpoint.path + suffix, body, {
                "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
                "Accept": "text/event-stream, application/json", "User-Agent": "MetroFlow/1.0",
            })
            yield connection.getresponse()
        finally:
            connection.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, body, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        gateway = self.server.gateway
        with gateway.lock:
            gateway.count += 1
            number = gateway.count
        stem = f"{number:06}"
        start = time.monotonic()
        route = urlsplit(self.path).path
        row = {"request": number, "window": gateway.clock(), "route": route, "upstream": False, "status": 400}
        pass_headers = False
        try:
            local_key = self.headers.get("Authorization", "").removeprefix("Bearer ") or self.headers.get("x-api-key", "")
            if not secrets.compare_digest(local_key, gateway.local):
                row["status"] = 401
                raise WireError("The local transport credential is invalid.")
            routes = ("/v1/responses", "/v1/responses/compact") if gateway.family == "codex" else (
                "/v1/messages", "/v1/messages/count_tokens")
            if route not in routes or urlsplit(self.path).netloc:
                row["status"] = 404
                raise WireError("Only fixed model routes are available.")
            length = int(self.headers.get("Content-Length", -1))
            if not 0 < length <= LIMIT:
                raise WireError("The native request has an invalid length.")
            raw = self.rfile.read(length)
            if self.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            query = json.loads(gateway.checked(raw))
            if query.get("model") != gateway.model:
                raise WireError("The native client requested a different model.")
            if gateway.family == "codex" and route == "/v1/responses":
                if (query.get("reasoning") or {}).get("effort") != "high":
                    raise WireError("Codex must request high reasoning effort.")
                row["reasoning_effort"] = "high"
            assert_calls(query.get("input", []))
            assert_calls(query.get("messages", []))
            if "tools" in query:
                query["tools"] = visible_schemas(query["tools"])
            gateway.archive(stem + ".native.json.gz", raw)
            if route.endswith("count_tokens"):
                row.update(status=200, estimated_tokens=max(1, len(raw) // 4), completed=True)
                self.send(200, wire({"input_tokens": row["estimated_tokens"]}).encode())
                return
            if gateway.family == "claude":
                outgoing = translate(query, gateway.reasoning, ALLOWED, model=gateway.model)
                outgoing["thinking"] = {"type": "disabled"}
                suffix = "/chat/completions"
            else:
                outgoing = query
                suffix = route.removeprefix("/v1")
            request = wire(outgoing).encode()
            gateway.archive(stem + ".request.json.gz", request)
            row["request_sha256"] = digest(request)
            if gateway.fixture:
                mime, body, usage = gateway.fixture(query, outgoing, route, row["window"], number)
                gateway.archive(stem + ".response.gz", body)
                row.update(status=200, completed=True, usage=usage, provider_model=gateway.model)
                self.send(200, body, mime)
                return
            row["upstream"] = True
            with gateway.upstream(suffix, request) as response:
                row["status"] = response.status
                row["provider_id"] = response.getheader("x-request-id") or response.getheader("x-tt-logid")
                mime = response.getheader("Content-Type", "application/json")
                if response.status != 200:
                    error = response.read(LIMIT + 1)
                    try:
                        gateway.archive(stem + ".error.gz", error)
                    except WireError:
                        pass
                    self.send(response.status, wire({"error": {"message": "Fixed provider returned an error.",
                                                             "type": "api_error"}}).encode())
                    return
                if gateway.family == "claude":
                    raw_reply = gateway.checked(response.read(LIMIT + 1))
                    gateway.archive(stem + ".provider.json.gz", raw_reply)
                    reply = json.loads(raw_reply)
                    message = anthropic(reply, gateway.reasoning)
                    assert_calls(message)
                    row.update(usage=reply["usage"], provider_model=reply["model"], completed=True)
                    if query.get("stream"):
                        body = b"".join(sse(event["type"], event) for event in stream_events(message))
                        mime = "text/event-stream"
                    else:
                        body = wire(message).encode()
                    gateway.archive(stem + ".response.gz", body)
                    self.send(200, body, mime)
                elif "text/event-stream" in mime:
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.end_headers()
                    pass_headers = True
                    with gzip.open(gateway.wire_path / (stem + ".response.gz"), "wb", compresslevel=3) as log:
                        for frame in read_sse(response):
                            gateway.checked(frame)
                            item = event_json(frame)
                            if item:
                                assert_calls(item)
                                if item.get("type") in {"response.completed", "response.incomplete", "response.failed"}:
                                    final = item["response"]
                                    row.update(usage=final.get("usage"), provider_model=final.get("model"),
                                               completed=item["type"] == "response.completed", terminal=item["type"])
                            log.write(frame)
                            self.wfile.write(frame)
                            self.wfile.flush()
                else:
                    body = gateway.checked(response.read(LIMIT + 1))
                    reply = json.loads(body)
                    assert_calls(reply)
                    gateway.archive(stem + ".response.gz", body)
                    row.update(usage=reply.get("usage"), provider_model=reply.get("model"), completed=True)
                    self.send(200, body, mime)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, AssertionError) as exc:
            row["error"] = str(exc) if isinstance(exc, WireError) else type(exc).__name__
            if not pass_headers:
                try:
                    self.send(row["status"] if row["status"] >= 400 else 502, wire({
                        "type": "error", "error": {"type": "api_error", "message": row["error"]}
                    }).encode())
                except OSError:
                    pass
        finally:
            with gateway.lock:
                append(gateway.root / "provider.jsonl", {**row, "seconds": round(time.monotonic() - start, 4)})


@contextmanager
def serve(socket_path, handler, **attributes):
    with socketserver.ThreadingUnixStreamServer(str(socket_path), handler) as server:
        server.daemon_threads = True
        for name, value in attributes.items():
            setattr(server, name, value)
        socket_path.chmod(0o666)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()
