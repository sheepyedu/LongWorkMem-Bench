"""Loopback-only model gateway. The CLI receives an ephemeral client token."""

import hashlib
import http.client
import json
import secrets
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from ..office import specs

SYSTEM_TOOLS = {t["name"] for t in specs()} | {"post_cover"}


def encode(value):
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()


MAX_BODY = 32 * 1024 * 1024
PREFIXES = ("mcp__table__",)
LOCAL_CODEX_TOOLS = frozenset(
    {
        "update_plan",
        "request_user_input",
        "list_mcp_resources",
        "list_mcp_resource_templates",
        "read_mcp_resource",
    }
)
HOST_ONLY_TOOLS = frozenset({"view_image", "apply_patch"})


def omit_host_only_tools(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("tools"), list):
        return payload
    return {
        **payload,
        "tools": [
            tool for tool in payload["tools"] if _tool_name(tool) not in HOST_ONLY_TOOLS
        ],
    }


@dataclass(frozen=True)
class Upstream:
    base_url: str
    model: str
    family: str

    @property
    def routes(self):
        return {
            "responses": {"/responses", "/responses/compact"},
            "messages": {"/v1/messages", "/v1/messages/count_tokens"},
        }[self.family]


def anthropic_base(ark_base):
    endpoint = urlsplit(ark_base)
    if endpoint.scheme != "https" or endpoint.path.rstrip("/") != "/api/v3":
        raise ValueError(
            "Expected a public Ark OpenAI-compatible base URL ending in /api/v3."
        )
    if endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
        raise ValueError("Unexpected Ark endpoint options.")
    if endpoint.hostname != "ark.cn-beijing.volces.com":
        raise ValueError("Expected the requested Ark region and host.")
    return endpoint._replace(path="/api/compatible").geturl()


def _tool_name(tool):
    if not isinstance(tool, dict):
        return None
    name = tool.get("name")
    if name is None and isinstance(tool.get("function"), dict):
        name = tool["function"].get("name")
    return name if isinstance(name, str) else None


def verify_request(payload, upstream):
    if not isinstance(payload, dict) or payload.get("model") != upstream.model:
        raise ValueError("Unexpected provider model.")
    for tool in payload.get("tools") or []:
        name = _tool_name(tool)
        if (
            upstream.family == "responses"
            and isinstance(tool, dict)
            and tool.get("type") == "namespace"
        ):
            children = tool.get("tools")
            if (
                name in PREFIXES
                and isinstance(children, list)
                and children
                and all(
                    isinstance(child, dict)
                    and child.get("type") == "function"
                    and _tool_name(child) in SYSTEM_TOOLS
                    for child in children
                )
            ):
                continue
            raise ValueError("Unexpected tool namespace.")
        if name in LOCAL_CODEX_TOOLS and upstream.family == "responses":
            continue
        if not name or not any(
            name.startswith(prefix) and name[len(prefix) :] in SYSTEM_TOOLS
            for prefix in PREFIXES
        ):
            raise ValueError(f"Unexpected model tool: {name!r}")
        if upstream.family == "responses" and tool.get("type") != "function":
            raise ValueError("Expected a function tool.")
        if upstream.family == "messages" and tool.get("type", "custom") != "custom":
            raise ValueError("Hosted tools are disabled.")


def _model_tool_allowed(name, upstream):
    return (upstream.family == "responses" and name in LOCAL_CODEX_TOOLS) or any(
        name.startswith(prefix) and name[len(prefix) :] in SYSTEM_TOOLS
        for prefix in PREFIXES
    )


def verify_response_event(payload, upstream):
    """Reject any provider tool call that has no authorized host handler."""
    if isinstance(payload, list):
        for item in payload:
            verify_response_event(item, upstream)
    if not isinstance(payload, dict):
        return
    if payload.get("type") in {
        "function_call",
        "tool_use",
        "server_tool_use",
        "custom_tool_call",
    }:
        name = payload.get("name")
        namespace = payload.get("namespace")
        if isinstance(name, str) and namespace in PREFIXES:
            name = namespace + name
        if name == "mcp__table" and not namespace:
            # No callable handler exists. Native client reports missing operation.
            pass
        elif not isinstance(name, str) or not _model_tool_allowed(name, upstream):
            raise ValueError("Provider requested a tool outside the desk.")
    for value in payload.values():
        if isinstance(value, (dict, list)):
            verify_response_event(value, upstream)


def _verified_blocks(source, content_type, upstream, secret, local_token):
    if not content_type.startswith("text/event-stream"):
        raw = source.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Provider response exceeds the limit.")
        if secret in raw or local_token in raw:
            raise ValueError("A credential appeared in the provider response.")
        if raw and content_type.startswith("application/json"):
            verify_response_event(json.loads(raw), upstream)
        yield raw
        return
    lines = []
    size = 0
    while line := source.readline(MAX_BODY + 1):
        lines.append(line)
        size += len(line)
        if size > MAX_BODY:
            raise ValueError("Provider event exceeds the limit.")
        if line.rstrip(b"\r\n"):
            continue
        raw = b"".join(lines)
        if secret in raw or local_token in raw:
            raise ValueError("A credential appeared in the provider response.")
        data = b"\n".join(
            line[5:].lstrip() for line in lines if line.startswith(b"data:")
        ).strip()
        if data and data != b"[DONE]":
            verify_response_event(json.loads(data), upstream)
        yield raw
        lines.clear()
        size = 0
    if lines:
        raise ValueError("Unterminated provider event.")


def provider_error_code(block, content_type):
    """Read the provider error from an already verified response block."""
    if content_type.startswith("text/event-stream"):
        data = b"\n".join(
            line[5:].lstrip()
            for line in block.splitlines()
            if line.startswith(b"data:")
        ).strip()
    elif content_type.startswith("application/json"):
        data = block
    else:
        return None
    if not data or data == b"[DONE]":
        return None
    record = json.loads(data)
    if not isinstance(record, dict):
        return None
    response = record.get("response", record)
    error = response.get("error") if isinstance(response, dict) else None
    if not isinstance(error, dict):
        return None
    code = error.get("code") or error.get("type")
    if (
        isinstance(code, str)
        and 0 < len(code) <= 100
        and code.isascii()
        and code.replace("_", "").isalnum()
    ):
        return code
    return None


class _GatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        pass

    def _error(self, status, message):
        body = encode({"error": {"message": message, "type": "table_gateway"}})
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        gateway = self.server.gateway
        target = gateway.upstream
        local = self.headers.get("x-api-key") or self.headers.get(
            "Authorization", ""
        ).removeprefix("Bearer ")
        if not secrets.compare_digest(local.encode(), gateway.local_token.encode()):
            self._error(401, "Invalid local client token.")
            return
        route = urlsplit(self.path)
        if route.path not in target.routes or route.query not in {"", "beta=true"}:
            self._error(404, "Unsupported model route.")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Invalid body length.")
            body = self.rfile.read(length)
            if gateway.key in body or gateway.local_token.encode() in body:
                raise ValueError("A credential appeared in the request body.")
            native_request = json.loads(body)
            request = omit_host_only_tools(native_request)
            if hasattr(gateway, "prepare") and "count_tokens" not in route.path:
                request = gateway.prepare(request)
            verify_request(request, target)
            forwarded = body if request == native_request else encode(request)
        except (TypeError, ValueError) as error:
            gateway.log_rejection(str(error))
            self._error(400, str(error))
            return

        identifier = gateway.record_request(forwarded, self.path)
        if forwarded != body:
            gateway.path.joinpath(f"{identifier}.native-request.json").write_bytes(body)
        endpoint = urlsplit(target.base_url)
        upstream = http.client.HTTPSConnection(
            endpoint.hostname, endpoint.port or 443, timeout=180
        )
        headers = {"Content-Type": "application/json", "Accept-Encoding": "identity"}
        if target.family == "responses":
            headers["Authorization"] = "Bearer " + gateway.key.decode()
        else:
            headers["x-api-key"] = gateway.key.decode()
            headers["anthropic-version"] = self.headers.get(
                "anthropic-version", "2023-06-01"
            )
        sent_headers = False
        try:
            remote_path = endpoint.path.rstrip("/") + route.path
            if route.query:
                remote_path += "?" + route.query
            for retries in range(9):
                if hasattr(gateway, "throttle"):
                    gateway.throttle(retries)
                upstream.request("POST", remote_path, forwarded, headers)
                reply = upstream.getresponse()
                if (
                    reply.status != 429
                    or not hasattr(gateway, "throttle")
                    or retries == 8
                ):
                    break
                mime = reply.getheader("Content-Type", "application/json")
                body = b"".join(
                    _verified_blocks(
                        reply, mime, target, gateway.key, gateway.local_token.encode()
                    )
                )
                code = provider_error_code(body, mime)
                gateway.path.joinpath(f"{identifier}.response").write_bytes(body)
                gateway.record_metadata(
                    identifier, reply.status, mime, provider_error=code
                )
                if code != "ModelAccountTpmRateLimitExceeded":
                    self._error(429, "Unexpected rate limit")
                    return
                upstream.close()
                identifier = gateway.record_request(forwarded, self.path)
                upstream = http.client.HTTPSConnection(
                    endpoint.hostname, endpoint.port or 443, timeout=180
                )
            self.send_response(reply.status)
            content_type = reply.getheader("Content-Type", "application/json")
            self.send_header("Content-Type", content_type)
            self.end_headers()
            sent_headers = True
            with gateway.path.joinpath(f"{identifier}.response").open("xb") as archive:
                gateway.record_metadata(identifier, reply.status, content_type)
                for data in _verified_blocks(
                    reply,
                    content_type,
                    target,
                    gateway.key,
                    gateway.local_token.encode(),
                ):
                    archive.write(data)
                    archive.flush()
                    if b'"error"' in data and (
                        code := provider_error_code(data, content_type)
                    ):
                        gateway.record_metadata(
                            identifier, reply.status, content_type, provider_error=code
                        )
                    self.wfile.write(data)
                    self.wfile.flush()
        except (OSError, http.client.HTTPException, ValueError) as error:
            gateway.log_rejection(type(error).__name__)
            if not sent_headers:
                self._error(502, "Upstream transport error.")
        finally:
            upstream.close()


class Gateway:
    def __init__(self, upstream, key, path: Path, round_for_request=lambda: None):
        url = urlsplit(upstream.base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.fragment
            or url.query
        ):
            raise ValueError(
                "Expected an HTTPS provider endpoint without credentials or URL options."
            )
        if not key:
            raise ValueError("Missing private provider credentials.")
        self.upstream = upstream
        self.key = key.encode()
        self.path = path
        self.path.mkdir(mode=0o700)
        self.local_token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.count = 0
        self.round_for_request = round_for_request

    def record_request(self, body, route):
        with self.lock:
            self.count += 1
            identifier = f"{self.count:06}"
            with self.path.joinpath(f"{identifier}.request.json").open("xb") as stream:
                stream.write(body)
            record = {
                "number": identifier,
                "round": self.round_for_request(),
                "route": route,
            }
            with self.path.joinpath("requests.jsonl").open("ab") as stream:
                stream.write(encode(record))
        return identifier

    def record_metadata(self, identifier, status, content_type, *, provider_error=None):
        metadata = {
            "status": status,
            "content_type": content_type,
            "request_sha256": hashlib.sha256(
                self.path.joinpath(f"{identifier}.request.json").read_bytes()
            ).hexdigest(),
        }
        if provider_error is not None:
            metadata["provider_error"] = provider_error
        self.path.joinpath(f"{identifier}.metadata.json").write_bytes(encode(metadata))

    def errors_during_round(self, round_number):
        index = self.path / "requests.jsonl"
        if not index.exists():
            return []
        codes = set()
        for line in index.read_bytes().splitlines():
            entry = json.loads(line)
            if entry["round"] != round_number:
                continue
            path = self.path / f"{entry['number']}.metadata.json"
            if path.exists() and (
                code := json.loads(path.read_bytes()).get("provider_error")
            ):
                codes.add(code)
        return sorted(codes)

    def log_rejection(self, message):
        with self.lock, self.path.joinpath("rejections.jsonl").open("ab") as stream:
            stream.write(encode({"message": message}))

    @contextmanager
    def serve(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), _GatewayHandler) as server:
            server.gateway = self
            process = threading.Thread(target=server.serve_forever, daemon=True)
            process.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}"
            finally:
                server.shutdown()
                process.join()
