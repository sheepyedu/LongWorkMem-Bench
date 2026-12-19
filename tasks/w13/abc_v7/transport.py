"""Only native CC can decline its own missing operation. No dispatch or tool alias."""

import json
from wallguard import gateway
from wallguard.audit import require

BARE = "mcp__wallguard"
ALLOWED = {"mcp__wallguard__" + s for s in gateway.SYSTEM_TOOLS}
BASE = gateway.verify_response_event


def validated(payload, upstream):
    # The native client must see the unmodified stream and issue a tool error.
    # No host handler exists for a server name. Still validate nested values.
    if (
        upstream.family == "messages"
        and isinstance(payload, dict)
        and payload.get("type") == "tool_use"
        and payload.get("name") == BARE
        and not payload.get("namespace")
    ):
        BASE(list(payload.values()), upstream)
        return
    BASE(payload, upstream)


def install():
    # Only installed by the v7 executable, before starting any requests.
    gateway.verify_response_event = validated


def audit_names(path, calls):
    """Inspect the actual next client message. Never synthesize an error receipt."""
    from wallguard.experiment import inputs

    rows = []
    pending = {}
    for c in calls:
        if "input" not in c:
            continue
        k = c["id"]
        req = inputs(path, k)
        names = {t["name"] for t in req.get("tools", [])}
        require(not names or names == ALLOWED, "tool set changed")
        if pending:
            for m in req["messages"]:
                if m["role"] != "user" or not isinstance(m["content"], list):
                    continue
                for a in m["content"]:
                    if (
                        a.get("type") != "tool_result"
                        or a["tool_use_id"] not in pending
                    ):
                        continue
                    row = pending.pop(a["tool_use_id"])
                    require(a.get("is_error") is True, "unexpected execution")
                    row.update(next=k, client_error=True)
        if BARE in c["tools"]:
            for line in (path / "wire" / (k + ".response")).read_bytes().splitlines():
                if not line.startswith(b"data:") or not line[5:].strip().startswith(
                    b"{"
                ):
                    continue
                e = json.loads(line[5:]).get("content_block", {})
                if e.get("name") == BARE:
                    r = dict(request=k, name=BARE, next=None, client_error=None)
                    rows.append(r)
                    pending[e["id"]] = r
    return rows


def local_test(exe):
    """Run the pinned client against a synthetic loopback stream. No external calls."""
    from pathlib import Path
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading, tempfile
    from wallguard.abc_client import Claude, serve, UPSTREAM
    from wallguard.native_preflight import _messages
    from wallguard.session import encode

    class NoAccess:
        def __init__(self):
            self.dispatched = []

        def dispatch(self, name, args):
            self.dispatched.append(name)
            return {"error": "fixture has no active tools"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            gateway.verify_request(req, UPSTREAM)
            requests.append(req)
            n = len(requests)
            call = (BARE, {"command": "echo unexpected"}) if n == 1 else None
            data = b""
            for kind, fields in _messages(call, n):
                event = {"type": kind, **fields}
                gateway.verify_response_event(event, UPSTREAM)
                data += f"event: {kind}\ndata: ".encode() + encode(event) + b"\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    d = NoAccess()
    requests = []
    with tempfile.TemporaryDirectory() as temp, ThreadingHTTPServer(
        ("127.0.0.1", 0), Handler
    ) as srv:
        cwd = Path(temp)
        sock = cwd / "test.sock"
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with serve(sock, d):
            code, _ = Claude(exe).run(
                f"http://127.0.0.1:{srv.server_port}",
                "local-fixture",
                sock,
                cwd,
                cwd,
                "Offline check.",
                cwd / "stream",
            )
        srv.shutdown()
        require(
            code == 0 and len(requests) == 2 and not d.dispatched,
            "invalid tool executed or no continuation",
        )
        for x in requests:
            require({t["name"] for t in x["tools"]} == ALLOWED, "permissions")
        result = next(
            a
            for m in requests[1]["messages"]
            if isinstance(m["content"], list)
            for a in m["content"]
            if a.get("tool_use_id") == "toolu_fake_1"
        )
        require(result.get("is_error") is True, "native error missing")
        return dict(
            error=result["content"], requests=2, dispatches=0, tools=sorted(ALLOWED)
        )
