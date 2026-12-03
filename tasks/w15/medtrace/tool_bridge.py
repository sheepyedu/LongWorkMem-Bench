"""Identical local MCP tools for both native clients."""

from contextlib import contextmanager
from functools import cached_property
import json
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import threading

from .common import append_json, encode, utc
from .corpus import tokenizer

SERVER = {"name": "MedTrace desk", "version": "2.0.0"}
MODERN_PROTOCOL = "2026-07-28"
VERSION_KEY = "io.modelcontextprotocol/protocolVersion"
CAP = 64 * 1024
MESSAGE_LIMIT = 512 * 1024
OUTPUT_OPTIONS = {
    "max_output_chars": "Optional limit on returned characters",
    "max_output_tokens": "Optional limit on returned o200k tokens",
}
TOOLS = {
    "shell": ("Run Bash with /desk as the working directory in an offline workspace.",
              {"command": "Bash command", **OUTPUT_OPTIONS}, ("command",)),
    "order_independent_lab_test": ("Order an independent laboratory investigation in the current window.",
                                  {"node_id": "Sample or node identifier", "sample_pallet_id": "Optional pallet identifier"},
                                  ("node_id",)),
    "audit_coa_raw_chromatogram": ("Request the instrument acquisition record for a certificate.",
                                  {"coa_id": "Certificate identifier"}, ("coa_id",)),
    "verify_custody_and_udi_trace": ("Request a custody or UDI trace for a shipment, lot, sample or recorded docket.",
                                     {"lot_or_shipment_id": "Identifier on the underlying record"},
                                     ("lot_or_shipment_id",)),
    "query_qms_stakeholder": ("Request a written response to a specific question from a stakeholder.",
                              {"role": "Stakeholder role", "topic": "Question or topic"}, ("role", "topic")),
    "submit_commit": ("Submit the current decision file for syntax and publicly listed capacity checks.",
                      {}, ()),
}
PROBE_NAMES = {
    "order_independent_lab_test": "lab_test", "audit_coa_raw_chromatogram": "coa_audit",
    "verify_custody_and_udi_trace": "custody_trace", "query_qms_stakeholder": "stakeholder_query",
}


READ_PREFIX = """
import sys

remaining = int(sys.argv[1])
while chunk := sys.stdin.buffer.read(65536):
    if remaining:
        written = sys.stdout.buffer.write(chunk[:remaining])
        remaining -= written
"""



class Bridge:
    def __init__(self, session, runtime, log):
        self.session = session
        self.runtime = runtime
        self.log = log
        self.lock = threading.Lock()

    @cached_property
    def output_encoder(self):
        return tokenizer()

    def _run(self, name, inputs):
        if name not in TOOLS:
            return {"error": "Unknown MedTrace tool."}, None
        _, fields, required = TOOLS[name]
        if not isinstance(inputs, dict) or not set(required) <= set(inputs) <= fields.keys():
            return {"error": "Arguments do not match the published tool shape."}, None
        ceiling = 64 * 1024 if name == "shell" else 2048
        for field in sorted(OUTPUT_OPTIONS.keys() & inputs.keys()):
            limit = inputs[field]
            if type(limit) is not int or not 1 <= limit <= CAP:
                return {"error": f"{field} must be an integer from 1 to 65536."}, None
        if not all(isinstance(value, str) and 0 < len(value.strip()) <= ceiling and "\x00" not in value
                   for field, value in inputs.items() if field not in OUTPUT_OPTIONS):
            return {"error": "Expected nonempty string arguments within the length limit."}, None
        if self.session.mode != "investigating":
            return {"error": "The decision window is closed."}, None
        if name == "submit_commit":
            return self.session.submit(), None
        if name in PROBE_NAMES:
            return self.session.inquire(PROBE_NAMES[name], inputs), None
        try:
            result = self.runtime.call(
                "participant",
                ["/bin/bash", "-c",
                 'set -o pipefail; timeout --kill-after=2 30 bash -c "$1" 2>&1 | python3 -c "$2" "$3"',
                 "medtrace", inputs["command"], READ_PREFIX, str(CAP + 1)],
                session=self.session, timeout=38,
            )
        except subprocess.TimeoutExpired:
            return {"status": "command_timeout"}, None
        response = result.stdout + result.stderr
        visible = response[:CAP].decode(errors="replace")
        max_chars = inputs.get("max_output_chars", CAP)
        truncated = len(response) > CAP or len(visible) > max_chars
        visible = visible[:max_chars]
        if max_tokens := inputs.get("max_output_tokens"):
            tokens = self.output_encoder.encode_ordinary(visible)
            if len(tokens) > max_tokens:
                visible = self.output_encoder.decode(tokens[:max_tokens], errors="ignore")
                truncated = True
        return {"status": "completed", "exit_code": result.returncode,
                "truncated": truncated, "output": visible}, result.resources

    def dispatch(self, name, inputs):
        with self.lock:
            started = utc()
            result, resources = self._run(name, inputs)
            append_json(self.log, {
                "round": self.session.round, "timestamp": started, "finished_at": utc(),
                "tool": name, "arguments": inputs, "result": result, "resources": resources,
            })
            return result


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        raw = self.rfile.readline(MESSAGE_LIMIT + 1)
        try:
            if len(raw) > MESSAGE_LIMIT:
                raise ValueError("Request limit")
            request = json.loads(raw)
            result = self.server.bridge.dispatch(request["name"], request.get("arguments", {}))
        except (ValueError, KeyError, TypeError):
            result = {"error": "Malformed tool request."}
        self.wfile.write(encode(result))


@contextmanager
def serve(path, bridge):
    with socketserver.ThreadingUnixStreamServer(str(path), Handler) as server:
        server.bridge = bridge
        path.chmod(0o600)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()
            path.unlink(missing_ok=True)


def tool_definitions():
    return [
        {
            "name": name, "description": description,
            "annotations": {"openWorldHint": False, "readOnlyHint": False, "destructiveHint": False},
            "inputSchema": {
                "type": "object",
                "properties": {
                    field: {"description": label, **(
                        {"type": "integer", "minimum": 1, "maximum": CAP} if field in OUTPUT_OPTIONS
                        else {"type": "string"}
                    )} for field, label in fields.items()
                },
                "required": list(required), "additionalProperties": False,
            },
        }
        for name, (description, fields, required) in TOOLS.items()
    ]


def answer(method, params, path):
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2024-11-05"), "capabilities": {"tools": {}},
                "serverInfo": SERVER}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tool_definitions()}
    if method in ("resources/list", "resources/templates/list", "prompts/list"):
        return {{ "resources/list": "resources", "resources/templates/list": "resourceTemplates",
                  "prompts/list": "prompts"}[method]: []}
    if method != "tools/call":
        return None
    with socket.socket(socket.AF_UNIX) as transport:
        transport.settimeout(60)
        transport.connect(str(path))
        with transport.makefile("rwb") as stream:
            stream.write(encode(params))
            stream.flush()
            result = json.loads(stream.readline(MESSAGE_LIMIT))
    return {"content": [{"type": "text", "text": encode(result).decode().rstrip("\n")}],
            "isError": "error" in result}


def main():
    socket_path = Path(sys.argv[1])
    for line in sys.stdin:
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "id" not in request:
            continue
        result = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            params = request.get("params", {})
            method = request["method"]
            reply = answer(method, params, socket_path)
            if reply is None:
                result["error"] = {"code": -32601, "message": "Unknown MedTrace protocol method."}
            else:
                if method != "server/discover" and params.get("_meta", {}).get(VERSION_KEY) == MODERN_PROTOCOL:
                    reply["resultType"] = "complete"
                result["result"] = reply
        except (KeyError, TypeError, OSError, ValueError):
            result["error"] = {"code": -32603, "message": "MedTrace tool connection failed."}
        sys.stdout.buffer.write(encode(result))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
