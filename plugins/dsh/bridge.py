"""Exchange native DSH tool calls with the current benchmark turn."""

from base64 import b64decode
from contextlib import contextmanager, suppress
from hashlib import sha256
import json
from socketserver import StreamRequestHandler, UnixStreamServer
from threading import Lock, Thread


def append_json(path, row):
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")


class ToolBridge:
    def __init__(self, session_id, specs, dispatch, journal):
        self.session_id = session_id
        self.names = {spec["name"] for spec in specs}
        self.dispatch = dispatch
        self.journal = journal
        self.lock = Lock()
        self.shift = None
        self.attempt = None
        self.receipts = {}
        self.failed = False

    @contextmanager
    def serve(self, socket_path):
        bridge = self

        class Handler(StreamRequestHandler):
            timeout = 5

            def handle(self):
                try:
                    line = self.rfile.readline(1 << 20)
                    if not line.endswith(b"\n"):
                        raise ValueError("Incomplete tool request")
                    result = bridge.call(json.loads(line))
                    reply = {"result": result}
                except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
                    with bridge.lock:
                        bridge.failed = True
                        append_json(bridge.journal, dict(sessionId=bridge.session_id,
                                                         shift=bridge.shift, attempt=bridge.attempt, phase="failed",
                                                         errorType=type(exc).__name__))
                    reply = {"error": "Benchmark tool bridge failed"}
                with suppress(OSError):
                    self.wfile.write(json.dumps(reply, ensure_ascii=False).encode() + b"\n")

        with UnixStreamServer(str(socket_path), Handler) as server:
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            worker.start()
            try:
                yield
            finally:
                server.shutdown()
                worker.join()

    def call(self, request):
        with self.lock:
            call_id, name, args = (request[key] for key in ("callId", "name", "args"))
            if (self.failed or self.shift is None or request["shift"] != self.shift
                    or request["sessionId"] != self.session_id
                    or not isinstance(call_id, str) or not call_id or name not in self.names
                    or not isinstance(args, dict)):
                raise ValueError("Tool invocation is outside the active turn")
            if call_id in self.receipts:
                old_name, old_args, result = self.receipts[call_id]
                if (old_name, old_args) != (name, args):
                    raise ValueError("Repeated tool call has different arguments")
                return result
            row = dict(sessionId=self.session_id, shift=self.shift, attempt=self.attempt, callId=call_id,
                       name=name, args=args)
            append_json(self.journal, dict(row, phase="started"))
            result = json.loads(json.dumps(self.dispatch(name, args), ensure_ascii=False, allow_nan=False))
            append_json(self.journal, dict(row, phase="completed", result=result))
            self.receipts[call_id] = (name, args, result)
            return result

    @contextmanager
    def turn(self, shift, *, attempt=None, dispatch=None):
        with self.lock:
            self.shift = shift
            self.attempt = attempt
            self.receipts.clear()
            original = self.dispatch
            if dispatch is not None:
                self.dispatch = dispatch
        try:
            yield
        finally:
            with self.lock:
                self.shift = None
                self.attempt = None
                self.dispatch = original

    def verify(self, events):
        """Match each DSH result to its source call and the host receipt."""
        with self.lock:
            if self.failed:
                raise ValueError("A benchmark tool call failed before receipt verification")
            verify_receipts(events, self.receipts)


def result_matches(data, result):
    block, = data["message"]["content"]
    if isinstance(result, dict) and result.get("type") == "image" and "data" in result:
        digest = sha256(b64decode(result["data"], validate=True)).hexdigest()
        return block["type"] == "image" and (data.get("meta") or {}).get("sourceSha256") == digest
    if block["type"] != "text":
        return False
    return block["text"] == result if isinstance(result, str) else json.loads(block["text"]) == result


def verify_receipts(events, receipts):
    calls = {}
    used = set()
    for event in events:
        if event["type"] == "tool/call":
            data = event["data"]
            call_id = data["callId"]
            if call_id not in receipts:
                raise ValueError(f"DSH tool call {call_id} has no host receipt")
            name, args, result = receipts[call_id]
            if data["name"] != name or json.loads(data["arguments"]) != args:
                raise ValueError("DSH tool arguments differ from the host receipt")
            calls[event["seq"]] = (call_id, result)
            used.add(call_id)
        elif event["type"] == "tool/result":
            source, = event["sourceEventSeqs"]
            if source not in calls:
                raise ValueError("DSH tool result has no matching call event")
            call_id, result = calls.pop(source)
            data = event["data"]
            if (data["message"]["toolCallId"] != call_id or data["message"].get("isError")
                    or not result_matches(data, result)):
                raise ValueError("DSH tool result differs from the host receipt")
    if calls or used != receipts.keys():
        raise ValueError("DSH tool receipts are incomplete")
