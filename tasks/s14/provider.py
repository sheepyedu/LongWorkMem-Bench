"""Host-only Responses transport. The native user namespace sees a single local socket."""

from contextlib import ExitStack, contextmanager
import gzip
from hashlib import sha256
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler
import json
import os
import re
from socketserver import UnixStreamServer
from threading import Thread

from tasks.codex_provider import restrict_request
from tasks.s12.provider_trace import encode
from .paddock import TOOLS
from .vault import compact

MODEL = "gpt-6.1-terra"
HOST = "cn.affordablerouter.com"
URL = "https://" + HOST + "/v1"
BANNED = re.compile(
    rb"Reference-100|s14-pitwall-score|/private/|anchors\.json|referee-canary|D[1-4]\.[1-3]\b|(?<![a-zA-Z0-9_-])sk-[a-zA-Z0-9_-]{20,}",
    re.I,
)
NAMES = {x["name"] for x in TOOLS}


def validate_action(event):
    for item in [event.get("item", {}), *event.get("response", {}).get("output", [])]:
        kind = item.get("type", "")
        if kind.endswith("_call") and not (
            kind == "function_call"
            and item.get("name") in NAMES
            and item.get("namespace") in (None, "functions")
        ):
            raise ValueError("The provider proposed a tool outside the desk.")


def public_check(data, canary=b""):
    if BANNED.search(data) or canary and canary in data:
        raise ValueError("Private material in model-bound input.")


def fixture(index):
    if index == 0:
        item = dict(
            type="function_call",
            id="fc_probe",
            call_id="call_probe",
            namespace="functions",
            name="status_board",
            arguments='{"scope":"fleet_health"}',
            status="completed",
        )
    elif index == 1:
        # A captured first-window failure reduced to its causal fields.
        item = dict(
            type="function_call",
            id="fc_seal",
            call_id="call_seal",
            namespace="functions",
            name="submit_decision",
            arguments=compact(
                {
                    "window_type": "pre_weekend",
                    "payload": {
                        "gp": 1,
                        "cars": {"A": {"setup": {"cooling": 4}, "start_compound": "Hard"}},
                        "rd_allocations": {"Aero_LowSpeed": {"million": 2.5, "hours": 18}},
                    },
                }
            ),
            status="completed",
        )
    elif index == 2:
        item = dict(
            type="function_call",
            id="fc_next",
            call_id="call_next",
            namespace="functions",
            name="submit_decision",
            arguments=compact({"window_type": "pre_race", "payload": {"gp": 1}}),
            status="completed",
        )
    else:
        item = dict(
            type="message",
            id=f"msg_probe{index}",
            role="assistant",
            status="completed",
            content=[dict(type="output_text", text="Pit wall connected.", annotations=[])],
        )
    response = dict(
        id=f"resp_probe{index}",
        object="response",
        status="completed",
        model=MODEL,
        output=[item],
        usage=dict(input_tokens=10, output_tokens=3, total_tokens=13),
    )
    events = [
        ("response.created", dict(response=dict(response, status="in_progress", output=[]))),
        ("response.output_item.added", dict(output_index=0, item=item)),
    ]
    if index >= 3:
        events.append(
            (
                "response.output_text.delta",
                dict(item_id=item["id"], output_index=0, content_index=0, delta="Pit wall connected."),
            )
        )
    events.extend(
        [
            ("response.output_item.done", dict(output_index=0, item=item)),
            ("response.completed", dict(response=response)),
        ]
    )
    return [
        (
            "event: "
            + kind
            + "\ndata: "
            + compact(dict(type=kind, sequence_number=n, **fields))
            + "\n\n"
        ).encode()
        for n, (kind, fields) in enumerate(events)
    ]


class Wire:
    def __init__(self, root, canary, fake):
        self.root = root
        self.canary = canary
        self.fake = fake
        self.seen = set()
        self.count = 0
        self.errors = []
        self.window = 0

    def store(self, path, data):
        public_check(data, self.canary)
        req = json.loads(data)
        if req.get("model") != MODEL:
            raise ValueError("Unexpected model.")
        tools = restrict_request(req, *TOOLS)
        # Responses otherwise promotes every business field to required, including
        # mutually exclusive orders belonging to other windows.
        for tool in tools:
            tool["strict"] = False
        if {t["name"] for t in tools} != NAMES:
            raise ValueError("Unexpected tool roster.")
        body = encode(req)
        public_check(body, self.canary)
        index = self.count
        self.count += 1
        ids = []
        for item in req.get("input", []):
            raw = encode(item)
            key = sha256(raw).hexdigest()
            ids.append(key)
            if key not in self.seen:
                self.seen.add(key)
                self.items.write(encode(dict(hash=key, first_request=index, item=item)) + b"\n")
        header = {k: v for k, v in req.items() if k != "input"}
        self.index.write(
            encode(
                dict(
                    index=index,
                    window=self.window,
                    path=path,
                    header=header,
                    items=ids,
                    sha256=sha256(body).hexdigest(),
                )
            )
            + b"\n"
        )
        self.items.flush()
        self.index.flush()
        return index, body


@contextmanager
def broker(arena, fake):
    trace = arena.dest / "trace"
    trace.mkdir(exist_ok=True)
    wire = Wire(trace, (arena.private / "referee-canary").read_bytes(), fake)
    secret = None if fake else os.environ["OPENAI_API_KEY"]
    path = arena.model / "provider.sock"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            upstream = None
            index = None
            try:
                if self.path not in ("/v1/responses", "/v1/responses/compact"):
                    self.send_error(404)
                    return
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if self.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                index, body = wire.store(self.path, raw)
                if fake:
                    status, ctype, request_id, chunks = (
                        200,
                        "text/event-stream",
                        "offline",
                        fixture(index),
                    )
                else:
                    upstream = HTTPSConnection(HOST, timeout=600)
                    upstream.request(
                        "POST",
                        self.path,
                        body,
                        {
                            "Content-Type": "application/json",
                            "Accept": "text/event-stream",
                            "Authorization": "Bearer " + secret,
                        },
                    )
                    response = upstream.getresponse()
                    status = response.status
                    ctype = response.getheader("Content-Type", "application/json")
                    request_id = response.getheader("x-request-id")
                    chunks = (
                        iter(response.readline, b"")
                        if "text/event-stream" in ctype
                        else iter(lambda: response.read(65536), b"")
                    )
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                if request_id:
                    self.send_header("X-Request-Id", request_id)
                self.end_headers()
                if status != 200:
                    # Never relay or persist arbitrary upstream diagnostic text containing credentials.
                    wire.errors.append(dict(request=index, status=status, request_id=request_id))
                    self.wfile.write(
                        encode(
                            {
                                "error": {
                                    "message": f"Provider returned HTTP {status}",
                                    "type": "upstream_error",
                                }
                            }
                        )
                    )
                    return
                with gzip.open(trace / f"response-{index:05}.gz", "xb") as evidence:
                    for part in chunks:
                        if secret and secret.encode() in part:
                            raise ValueError("Invalid upstream response.")
                        if not fake and "text/event-stream" in ctype and part.startswith(b"data:"):
                            event = part[5:].strip()
                            if event and event != b"[DONE]":
                                validate_action(json.loads(event))
                        evidence.write(part)
                        self.wfile.write(part)
                        self.wfile.flush()
            except (ValueError, OSError, TypeError, KeyError) as exc:
                wire.errors.append(dict(request=index, kind=type(exc).__name__))
                if index is None:
                    self.send_error(400, "Invalid native request")
            finally:
                if upstream:
                    upstream.close()
                (trace / "transport-errors.json").write_text(compact(wire.errors))
                self.close_connection = True

    with ExitStack() as stack:
        wire.items = stack.enter_context(gzip.open(trace / "provider-items.jsonl.gz", "xb"))
        wire.index = stack.enter_context(gzip.open(trace / "provider-inputs.jsonl.gz", "xb"))
        server = stack.enter_context(UnixStreamServer(str(path), Handler))
        os.chmod(path, 0o666)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield wire
        finally:
            server.shutdown()
            thread.join()
