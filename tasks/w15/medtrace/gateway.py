"""Private model gateway with per-request transport and body archives."""

from contextlib import contextmanager
from dataclasses import dataclass
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import re
import secrets
import socketserver
import threading
import time
from urllib.parse import urlsplit

from .common import append_json, digest, encode, utc, write_atomic
from .tool_bridge import TOOLS

SIZE = 32 * 1024 ** 2
FORBIDDEN_SECRET = re.compile(rb"(?<![a-zA-Z0-9])(?:sk-[a-zA-Z0-9-]{30,}|ark-[a-zA-Z0-9-]{25,})(?![a-zA-Z0-9])")
PREFIXES = ("mcp__medtrace__", "mcp__medtrace_")
NAMESPACES = {"mcp__medtrace", *PREFIXES}
ALLOWED_ROUTES = {
    "codex": {"/v1/responses", "/v1/responses/compact"},
    "claude": {"/v1/messages", "/v1/messages/count_tokens"},
}
ENDPOINTS = {
    "codex": ("cn.affordablerouter.com", "", "gpt-6.1-terra"),
    "claude": ("ark.cn-beijing.volces.com", "/api/compatible", "deepseek-v4-1-flash-261017"),
}


class InvalidModelPayload(ValueError):
    pass


def allowed_name(value):
    if not isinstance(value, str):
        return False
    return any(value.startswith(prefix) and value[len(prefix):] in TOOLS for prefix in PREFIXES)


def visible_tools(document):
    allowed = []
    for item in document.get("tools") or ():
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        if item.get("type") == "namespace" and name in NAMESPACES:
            nested = [entry for entry in item.get("tools", ())
                      if entry.get("type") == "function" and entry.get("name") in TOOLS]
            if nested:
                allowed.append({**item, "tools": nested})
        elif allowed_name(name) and item.get("type", "custom") in {"function", "custom"}:
            allowed.append(item)
    return allowed


def verify_event(value):
    if isinstance(value, list):
        for item in value:
            verify_event(item)
    if not isinstance(value, dict):
        return
    if value.get("type") in {"function_call", "tool_use", "server_tool_use", "custom_tool_call"}:
        name = value.get("name", "")
        namespace = value.get("namespace", "")
        if not isinstance(name, str) or not isinstance(namespace, str):
            raise InvalidModelPayload("Unexpected tool identity in model reply")
        if not (namespace in NAMESPACES and name in TOOLS) and not allowed_name(name):
            raise InvalidModelPayload("The reply requested an unavailable tool")
    for child in value.values():
        if isinstance(child, (dict, list)):
            verify_event(child)


def sensitive(blob, tokens):
    return any(value and value in blob for value in tokens) or bool(FORBIDDEN_SECRET.search(blob))


@dataclass(frozen=True)
class Reply:
    status: int
    mime: str
    body: bytes


class Gateway:
    def __init__(self, family, directory, round_fn, key="", stub=None, protected=()):
        self.family = family
        self.host, self.prefix, self.model = ENDPOINTS[family]
        self.directory = directory
        self.round_fn = round_fn
        self.key = key
        self.local = "w15-local-" + secrets.token_hex(24)
        self.tokens = tuple(value.encode() for value in set((key, self.local, *protected)) if value)
        self.stub = stub
        self.counter = 0
        self.lock = threading.Lock()
        self.requests = directory / "requests"
        self.requests.mkdir(parents=True)
        self.journal = directory / "gateway.jsonl"

    def allocate(self):
        with self.lock:
            self.counter += 1
            return self.counter

    def log(self, value):
        with self.lock:
            append_json(self.journal, value)

    def safe(self, blob):
        if sensitive(blob, self.tokens):
            raise InvalidModelPayload("A protected value reached the gateway payload boundary")
        return blob

    def outbound(self, raw):
        body = json.loads(self.safe(raw))
        if not isinstance(body, dict) or body.get("model") != self.model:
            raise InvalidModelPayload("The request did not specify the frozen model")
        if "tools" in body:
            body["tools"] = visible_tools(body)
        if "tool_choice" in body and isinstance(body["tool_choice"], dict):
            choice = body["tool_choice"]
            if "name" in choice and not allowed_name(choice["name"]):
                raise InvalidModelPayload("Tool choice lies outside the desk tool set")
        return body

    @contextmanager
    def remote(self, uri, body, client_headers):
        connection = HTTPSConnection(self.host, timeout=180)
        if self.family == "codex":
            headers = {"Authorization": f"Bearer {self.key}", "Accept": "text/event-stream, application/json"}
        else:
            headers = {"Authorization": f"Bearer {self.key}", "anthropic-version": "2023-06-01"}
            if beta := client_headers.get("anthropic-beta"):
                headers["anthropic-beta"] = beta
        headers["Content-Type"] = "application/json"
        headers["User-Agent"] = "MedTrace-W15-Gateway/2"
        try:
            connection.request("POST", self.prefix + uri, body, headers=headers)
            response = connection.getresponse()
            yield response
        finally:
            connection.close()

    def frames(self, response, mime, status):
        if mime.startswith("text/event-stream"):
            lines = []
            count = 0
            while line := response.readline(SIZE + 1):
                lines.append(line)
                count += len(line)
                if count > SIZE:
                    raise InvalidModelPayload("A streamed model event exceeded the transport limit")
                if line.rstrip(b"\r\n"):
                    continue
                raw = self.safe(b"".join(lines))
                data = b"\n".join(part[5:].lstrip() for part in lines if part.startswith(b"data:")).strip()
                if status == 200 and data and data != b"[DONE]":
                    verify_event(json.loads(data))
                yield raw
                lines.clear()
                count = 0
            if lines:
                raise InvalidModelPayload("Incomplete streamed model event")
        else:
            raw = self.safe(response.read(SIZE + 1))
            if len(raw) > SIZE:
                raise InvalidModelPayload("A model reply exceeded the transport limit")
            if status == 200 and mime.startswith("application/json") and raw:
                verify_event(json.loads(raw))
            yield raw


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):
        pass

    def _write_failure(self, code, message):
        data = encode({"error": {"message": message, "type": "w15_gateway"}})
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        gateway = self.server.gateway
        index = gateway.allocate()
        uri = self.path if not sensitive(self.path.encode(), gateway.tokens) else "[protected URI]"
        gateway.log({"id": index, "timestamp": utc(), "round": gateway.round_fn(), "uri": uri,
                     "method": "GET", "status": 405, "payload_forwarded": False})
        self._write_failure(405, "The desk gateway accepts model POST routes.")

    def do_POST(self):
        gateway = self.server.gateway
        index = gateway.allocate()
        started = time.monotonic()
        uri = self.path if not sensitive(self.path.encode(), gateway.tokens) else "[protected URI]"
        row = {"id": index, "timestamp": utc(), "round": gateway.round_fn(), "uri": uri, "method": "POST",
               "status": 400, "payload_forwarded": False}
        stem = f"{index:06d}"
        headers_sent = False
        with_error = ""
        try:
            token = self.headers.get("x-api-key") or self.headers.get("Authorization", "").removeprefix("Bearer ")
            if not secrets.compare_digest(token.encode(), gateway.local.encode()):
                row["status"] = 401
                raise InvalidModelPayload("Unauthorized local client")
            route = urlsplit(uri)
            if route.path not in ALLOWED_ROUTES[gateway.family] or route.query not in ("", "beta=true"):
                row["status"] = 404
                raise InvalidModelPayload("The local model route is unavailable")
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= size <= SIZE:
                row["status"] = 413
                raise InvalidModelPayload("Model request size is outside the transport limit")
            raw = gateway.safe(self.rfile.read(size))
            if len(raw) != size:
                raise InvalidModelPayload("Incomplete model request")
            write_atomic(gateway.requests / f"{stem}.client.json", raw)
            request = gateway.outbound(raw)
            forwarded = gateway.safe(encode(request))
            write_atomic(gateway.requests / f"{stem}.request.json", forwarded)
            row["provider_uri"] = "https://" + gateway.host + gateway.prefix + uri
            row["request_sha256"] = digest(forwarded)
            if gateway.stub:
                result = gateway.stub(request, route.path, row["round"])
                gateway.safe(result.body)
                row["status"] = result.status
                row["mode"] = "local-fixture"
                write_atomic(gateway.requests / f"{stem}.response", result.body)
                self.send_response(result.status)
                self.send_header("Content-Type", result.mime)
                self.end_headers()
                headers_sent = True
                self.wfile.write(result.body)
            else:
                row["payload_forwarded"] = True
                with gateway.remote(uri, forwarded, self.headers) as result:
                    mime = result.getheader("Content-Type", "application/octet-stream")
                    row.update(status=result.status, mime=mime)
                    self.send_response(result.status)
                    self.send_header("Content-Type", mime)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    headers_sent = True
                    path = gateway.requests / f"{stem}.response"
                    with path.open("xb") as log:
                        forwarding = True
                        for frame in gateway.frames(result, mime, result.status):
                            log.write(frame)
                            log.flush()
                            if forwarding:
                                try:
                                    self.wfile.write(frame)
                                    self.wfile.flush()
                                except (BrokenPipeError, ConnectionResetError):
                                    forwarding = False
                                    with_error = "client_disconnected"
        except (ValueError, OSError) as error:
            with_error = type(error).__name__
            if not headers_sent:
                if isinstance(error, OSError) and row["status"] == 400:
                    row["status"] = 502
                status = row["status"]
                try:
                    self._write_failure(status, "The local model gateway rejected or could not complete the request.")
                except OSError:
                    pass
        finally:
            row.update(finished_at=utc(), elapsed_seconds=round(time.monotonic() - started, 4))
            if with_error:
                row["transport_issue"] = with_error
            response = gateway.requests / f"{stem}.response"
            if response.is_file():
                row["response_sha256"] = digest(response.read_bytes())
            gateway.log(row)


@contextmanager
def serve(path, gateway):
    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as server:
        server.gateway = gateway
        path.chmod(0o600)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()
            path.unlink(missing_ok=True)
