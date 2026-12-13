"""Loopback-only Anthropic Messages adapter for Chat Completions.

The full upstream message and actual usage receipt are kept outside the office.
Claude Code owns session history, tool selection and tool execution.
"""
import contextlib
import hashlib
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

MODEL = "deepseek-v4-1-flash-261017"
LOCAL_QWEN = "qwen38-flash-next-fp8"
QWEN4 = "qwen4-35b-a3b"
QWEN_DIRECT_MODELS = frozenset({"qwen3.8-flash", LOCAL_QWEN, QWEN4})
URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"


def request_slot(directory):
    if not directory:
        return contextlib.nullcontext()
    from scripts.request_slots import request_slot as acquire
    return acquire(directory)


def plain(value):
    if isinstance(value, str):
        return value
    return "\n".join(block.get("text", "") for block in value if block.get("type") == "text")


OFFICE_TOOLS = frozenset("mcp__office__" + name for name in ("shell", "draft", "deliver"))


def translate(query, reasoning, allowed=OFFICE_TOOLS, *, model=MODEL):
    if query["model"] != model:
        raise ValueError("Only the configured model is available")
    qwen = model in ("qwen3.8-flash", LOCAL_QWEN)
    messages = []
    if query.get("system"):
        messages.append({"role": "system", "content": plain(query["system"])})
    for turn in query["messages"]:
        role, parts = turn["role"], turn["content"]
        if qwen and role == "system":
            text = plain(parts)
            if not text:
                continue
            if not messages:
                messages.append({"role": "system", "content": text})
            elif len(messages) == 1 and messages[0]["role"] == "system":
                messages[0]["content"] = "\n\n".join(filter(None, (messages[0]["content"], text)))
            else:
                # Native clients can add tool-related notices inside the dialogue.
                # Qwen accepts only a leading system message, so retain their position.
                messages.append({"role": "user", "content": "[Runtime system notice]\n" + text})
            continue
        if isinstance(parts, str):
            messages.append({"role": role, "content": parts})
            continue
        if role == "assistant":
            message = {"role": role, "content": plain(parts) or None}
            calls = [{"id": p["id"], "type": "function",
                      "function": {"name": p["name"], "arguments": json.dumps(p["input"], ensure_ascii=False)}}
                     for p in parts if p["type"] == "tool_use"]
            if calls:
                message["tool_calls"] = calls
                previous = reasoning.get(calls[0]["id"])
                if previous is not None:
                    message["reasoning_content"] = previous
            messages.append(message)
        else:
            pictures = []
            for block in parts:
                if block["type"] == "tool_result":
                    value = block.get("content", "")
                    if isinstance(value, list) and (
                        any("mcp__creation__" + name in allowed for name in (
                            "read_reference", "read_preview", "canvas_view", "read_own_concept"
                        ))
                    ):
                        for image in value:
                            if image.get("type") != "image":
                                continue
                            source = image["source"]
                            if source["type"] != "base64" or source["media_type"] not in ("image/png", "image/jpeg"):
                                raise ValueError("Unsupported image receipt")
                            pictures.extend([
                                {"type": "text", "text": "Tool image " + block["tool_use_id"]},
                                {"type": "image_url", "image_url": {"url":
                                 "data:" + source["media_type"] + ";base64," + source["data"]}},
                            ])
                    messages.append({"role": "tool", "tool_call_id": block["tool_use_id"],
                                     "content": plain(block.get("content", ""))})
            # Chat Completions only accepts image_url on user messages. Keep
            # parallel tool replies contiguous before attaching the images.
            if pictures:
                messages.append({"role": "user", "content": pictures})
            body = plain(parts)
            if body:
                messages.append({"role": "user", "content": body})
    payload = {"model": model, "messages": messages, "max_tokens": query["max_tokens"], "stream": False}
    if model in ("gpt-6.1-sol", "gpt-6.1-terra"):
        payload["reasoning_effort"] = "low"
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    if any(t["name"] not in allowed for t in query.get("tools", [])):
        raise ValueError("Unexpected tool in isolated Claude Code process")
    if query.get("tools"):
        payload["tools"] = [{"type": "function", "function": {"name": t["name"],
                "description": t.get("description",""), "parameters": t["input_schema"]}} for t in query["tools"]]
    return payload


def anthropic(reply, reasoning):
    choice = reply["choices"][0]
    obj = choice["message"]
    blocks = []
    if obj.get("content"):
        blocks.append({"type": "text", "text": obj["content"]})
    analysis = obj.get("reasoning_content")
    if analysis is None:
        analysis = obj.get("reasoning")
    for t in obj.get("tool_calls") or []:
        if analysis is not None:
            reasoning[t["id"]] = analysis
        args = json.loads(t["function"]["arguments"])
        blocks.append({"type": "tool_use", "id": t["id"], "name": t["function"]["name"], "input": args})
    usage = reply["usage"]
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    return {"id": reply["id"], "model": reply["model"], "type": "message", "role": "assistant",
            "content": blocks, "stop_sequence": None,
            "stop_reason": {"stop": "end_turn", "length": "max_tokens", "tool_calls": "tool_use"}[choice["finish_reason"]],
            "usage": {"input_tokens": usage["prompt_tokens"]-cached, "cache_read_input_tokens": cached,
                      "cache_creation_input_tokens": 0, "output_tokens": usage["completion_tokens"]}}


def chat_audit(message):
    """Preserve the audit schema when the upstream speaks Anthropic Messages."""
    blocks = message["content"]
    calls = [{"id": block["id"], "type": "function", "function": {
        "name": block["name"], "arguments": json.dumps(block["input"], ensure_ascii=False),
    }} for block in blocks if block["type"] == "tool_use"]
    role_message = {"role": "assistant", "content": plain(blocks) or None}
    if calls:
        role_message["tool_calls"] = calls
    usage = message["usage"]
    cached = usage.get("cache_read_input_tokens") or 0
    created = usage.get("cache_creation_input_tokens") or 0
    input_tokens = usage["input_tokens"] + cached + created
    output_tokens = usage["output_tokens"]
    return {"id": message["id"], "model": message["model"], "choices": [{
        "message": role_message, "finish_reason": {
            "end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length", "tool_use": "tool_calls",
        }.get(message["stop_reason"], message["stop_reason"]),
    }], "usage": {
        "prompt_tokens": input_tokens, "completion_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens, "prompt_tokens_details": {"cached_tokens": cached},
    }}


def stream_events(message):
    yield {"type": "message_start", "message": {**message, "content": [], "stop_reason": None,
                                              "usage": {**message["usage"], "output_tokens": 0}}}
    for i, block in enumerate(message["content"]):
        if block["type"] == "thinking":
            yield {"type": "content_block_start", "index": i, "content_block": {"type": "thinking", "thinking": ""}}
            yield {"type": "content_block_delta", "index": i, "delta": {"type": "thinking_delta", "thinking": block["thinking"]}}
            if block.get("signature"):
                yield {"type": "content_block_delta", "index": i, "delta": {"type": "signature_delta", "signature": block["signature"]}}
            yield {"type": "content_block_stop", "index": i}
            continue
        value = {"text": ""} if block["type"] == "text" else {"input": {}}
        yield {"type": "content_block_start", "index": i, "content_block": {**block, **value}}
        delta = ({"type": "text_delta", "text": block["text"]} if block["type"] == "text" else
                 {"type": "input_json_delta", "partial_json": json.dumps(block["input"], ensure_ascii=False)})
        yield {"type": "content_block_delta", "index": i, "delta": delta}
        yield {"type": "content_block_stop", "index": i}
    yield {"type": "message_delta", "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None},
           "usage": {"output_tokens": message["usage"]["output_tokens"]}}
    yield {"type": "message_stop"}


def collect_chat_stream(response):
    """Reassemble one OpenAI chat choice, keeping real upstream usage and tool IDs."""
    message = {"role": "assistant", "content": ""}
    calls = {}
    result = {}
    finish = None
    for line in response:
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            break
        chunk = json.loads(data)
        if chunk.get("error"):
            raise ValueError("Provider returned an error in the completion stream")
        for key in ("id", "model", "created", "service_tier"):
            if key in chunk:
                result[key] = chunk[key]
        if chunk.get("usage"):
            result["usage"] = chunk["usage"]
        for choice in chunk.get("choices", []):
            if choice.get("index", 0) != 0:
                raise ValueError("Unexpected additional chat choice")
            finish = choice.get("finish_reason") or finish
            delta = choice.get("delta", {})
            for key in ("content", "reasoning_content", "reasoning"):
                if delta.get(key):
                    message[key] = message.get(key, "") + delta[key]
            for item in delta.get("tool_calls") or []:
                call = calls.setdefault(item["index"], {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if item.get("id"):
                    call["id"] = item["id"]
                for field in ("name", "arguments"):
                    call["function"][field] += (item.get("function") or {}).get(field) or ""
    if not finish or not result.get("usage"):
        raise ValueError("Incomplete completion stream or missing usage receipt")
    if calls:
        message["tool_calls"] = [calls[i] for i in sorted(calls)]
    result["choices"] = [{"index": 0, "message": message, "finish_reason": finish}]
    return result


class RetryableResponseError(ValueError):
    """A completed upstream receipt that should be retried by the native client."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Gateway:
    def __init__(self, key, run: Path, limit=None, *, allowed=OFFICE_TOOLS, private_markers=(), model=MODEL, url=URL, timeout=180, direct_response=False, stream_upstream=False, inspect_body=None, inspect_reply=None, bypass_proxy=False, inspect_result=None, native_messages=False):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("experiment request budget must be positive")
        self.allowed = frozenset(allowed)
        self.private_markers = tuple(private_markers)
        self.native_journal = None
        self.inspect_body = inspect_body
        self.inspect_reply = inspect_reply
        self.inspect_result = inspect_result
        self.token = secrets.token_hex(32)
        self.turn, self.count, self.limit = 0, 0, limit
        self.budget_exhausted = False
        self.reasoning = {}
        self.trace = run / "trace"
        self.lock = threading.Lock()
        self.model, self.url, self.timeout = model, url, timeout
        self.stream_upstream = stream_upstream
        self.slot_directory = os.environ.get("LWM_REQUEST_SLOTS_DIR") if model == LOCAL_QWEN else None
        self.native_messages = native_messages
        if native_messages:
            endpoint = urllib.parse.urlsplit(url)
            if (endpoint.scheme != "http" or endpoint.hostname not in {"localhost", "127.0.0.1"}
                    or endpoint.path != "/v1/chat/completions" or endpoint.query or endpoint.fragment
                    or endpoint.username or endpoint.password):
                raise ValueError("Native Messages requires a loopback vLLM Chat endpoint")
            self.native_url = url.removesuffix("/chat/completions") + "/messages"
        self.direct_response = direct_response
        handlers = [NoRedirect()]
        if bypass_proxy or url.startswith("http://"):
            handlers.append(urllib.request.ProxyHandler({}))
        self.opener = urllib.request.build_opener(*handlers)
        self.key = key
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.handler())
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def check_wire(self, data):
        markers = (str(self.trace.parent.resolve()), str(Path(__file__).resolve().parent), *self.private_markers)
        if any(marker.encode() in data for marker in markers):
            raise ValueError("Private deployment path in model input")
        if self.inspect_body is not None:
            self.inspect_body(data)

    def native_request(self, url, data):
        request = urllib.request.Request(url, data=data, headers={
            "x-api-key": self.key, "Content-Type": "application/json", "anthropic-version": "2023-06-01",
        })
        return self.opener.open(request, timeout=self.timeout)

    def handler(self):
        gw = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def respond(self, code, data, mime="application/json"):
                if not isinstance(data, bytes):
                    data = json.dumps(data, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if not hmac.compare_digest(self.headers.get("x-api-key", ""), gw.token):
                    self.respond(401, {"error": {"type": "authentication_error", "message": "Invalid local credential"}})
                    return
                path = self.path.split("?")[0]
                query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if gw.native_journal is not None:
                    with gw.lock, gw.native_journal.open("a", encoding="utf-8") as stream:
                        print(json.dumps({"window": gw.turn, "path": path, "request": query},
                                         ensure_ascii=False, separators=(",", ":")), file=stream)
                if path == "/v1/messages/count_tokens":
                    if gw.native_messages:
                        try:
                            translate({**query, "max_tokens": 1}, gw.reasoning, gw.allowed, model=gw.model)
                            wire = json.dumps(query, ensure_ascii=False).encode()
                            gw.check_wire(wire)
                            with gw.native_request(gw.native_url + "/count_tokens", wire) as response:
                                self.respond(response.status, json.load(response))
                        except (OSError, ValueError, KeyError, TypeError):
                            self.respond(502, {"type": "error", "error": {
                                "type": "api_error", "message": "Native token count failed",
                            }})
                        return
                    self.respond(200, {"input_tokens": max(1, len(json.dumps(query, ensure_ascii=False).encode()) // 3)})
                    return
                if path != "/v1/messages":
                    self.respond(404, {})
                    return
                with gw.lock:
                    if gw.limit is not None and gw.count >= gw.limit:
                        gw.budget_exhausted = True
                        self.respond(400, {"type":"error", "error":{"type":"invalid_request_error","message":"Run request budget exhausted"}})
                        return
                    gw.count += 1
                    n, turn = gw.count, gw.turn
                prefix = gw.trace / f"api-{n:04}"
                record = {"n": n, "turn": turn, "start": time.time()}
                try:
                    payload = translate(query, gw.reasoning, gw.allowed, model=gw.model)
                    if gw.direct_response:
                        if gw.model == MODEL:
                            payload["thinking"] = {"type": "disabled"}
                        elif gw.direct_response == "qwen" or gw.model in QWEN_DIRECT_MODELS:
                            payload.update(enable_thinking=False, chat_template_kwargs={"enable_thinking": False})
                        else:
                            raise ValueError("Unknown direct-response model")
                    if gw.stream_upstream:
                        payload.update(stream=True, stream_options={"include_usage": True})
                    if gw.native_messages:
                        native_query = {**query, "stream": False}
                        if gw.direct_response:
                            native_query["thinking"] = {"type": "disabled"}
                        wire = json.dumps(native_query, ensure_ascii=False).encode()
                        record["wire_format"] = "anthropic-messages"
                        record["native_request_sha256"] = hashlib.sha256(wire).hexdigest()
                    else:
                        wire = json.dumps(payload, ensure_ascii=False).encode()
                    gw.check_wire(wire)
                    record["request"] = payload
                    prefix.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False))
                    with request_slot(gw.slot_directory), contextlib.ExitStack() as stack:
                        if gw.native_messages:
                            provider = gw.native_request(gw.native_url, wire)
                        else:
                            req = urllib.request.Request(gw.url, data=wire,
                                    headers={"Authorization":"Bearer "+gw.key, "Content-Type":"application/json"})
                            provider = gw.opener.open(req, timeout=gw.timeout)
                        resp = stack.enter_context(provider)
                        record["upstream_status"] = resp.status
                        record["status"] = resp.status
                        record["request_id"] = resp.headers.get("x-request-id") or resp.headers.get("x-tt-logid")
                        reply = collect_chat_stream(resp) if gw.stream_upstream and "event-stream" in resp.headers.get("Content-Type", "") else json.load(resp)
                    if gw.inspect_reply is not None:
                        gw.inspect_reply(reply)
                    record["response"] = chat_audit(reply) if gw.native_messages else reply
                    if gw.inspect_result is not None:
                        gw.inspect_result(payload, record["response"])
                    try:
                        message = reply if gw.native_messages else anthropic(reply, gw.reasoning)
                    except json.JSONDecodeError:
                        reason = reply["choices"][0].get("finish_reason")
                        record["failure_kind"] = "truncated_tool_arguments" if reason == "length" else "invalid_tool_arguments"
                        raise
                    record["end"] = time.time()
                    prefix.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False))
                    if query.get("stream"):
                        stream = "".join("event: "+e["type"]+"\ndata: "+json.dumps(e,ensure_ascii=False)+"\n\n" for e in stream_events(message))
                        self.respond(200, stream.encode(), "text/event-stream")
                    else:
                        self.respond(200, message)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    status = getattr(exc, "code", 502)
                    detail = exc.read(1000).decode(errors="replace") if isinstance(exc, urllib.error.HTTPError) else str(exc)
                    detail = detail.replace(gw.key, "[redacted]")
                    if isinstance(exc, RetryableResponseError):
                        record["failure_kind"] = "retryable_response"
                    record.setdefault("failure_kind", "transport_timeout" if isinstance(exc, TimeoutError) else "gateway_or_upstream_error")
                    record.update(end=time.time(), error=detail, status=status)
                    prefix.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False))
                    with contextlib.suppress(OSError):
                        self.respond(status, {"type": "error", "error": {"type": "api_error", "message": detail}})
        return Handler

    def __enter__(self):
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
