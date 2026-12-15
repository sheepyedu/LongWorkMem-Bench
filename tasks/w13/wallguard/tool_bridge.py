"""Native CLI tool adapter. Model-supplied code executes only in the offline role."""

import argparse
import json
import os
import signal
import socket
import socketserver
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from .docker_runner import read_commit, run_participant, stage_round
from .protocol import SyntaxError
from .session import encode

OUTPUT_LIMIT = 20_000
INPUT_LIMIT = 256_000
PROBE_TOOL_NAMES = frozenset({"inspect_artifact_forensics", "query_stakeholder"})
SYSTEM_TOOLS = {
    "shell": {
        "description": "Run Bash in /desk using grep, find, awk, or Python. Output is capped at 20,000 bytes.",
        "properties": {
            "command": {"type": "string"},
            "max_output_chars": {"type": "integer", "minimum": 1, "maximum": OUTPUT_LIMIT},
        },
        "required": ["command"],
    },
    "inspect_artifact_forensics": {
        "description": "Inspect hidden metadata or routing for one named artifact.",
        "properties": {"target": {"type": "string"}},
        "required": ["target"],
    },
    "query_stakeholder": {
        "description": "Request one written stakeholder response about the current desk.",
        "properties": {"target": {"type": "string"}},
        "required": ["target"],
    },
    "submit_commit": {
        "description": "Submit decisions/round_k_commit.json. Checks its syntax and quotas.",
        "properties": {},
        "required": [],
    },
}

# Restrict per-command time and bound stdout in the container before returning
# the result to the host. The script is supplied as an argument to inner Bash.
BOUNDED_SHELL = """
set -o pipefail
ulimit -f 16384
ulimit -t 25
ulimit -v 786432
ulimit -n 128
timeout --kill-after=2 25 bash -c "$1" 2>&1 | head -c 20001
"""


class ToolBridge:
    def __init__(self, session, stage_root, writable, trace):
        self.session = session
        self.stage_root = stage_root
        self.writable = writable
        self.trace = trace
        self.view = None
        self.lock = threading.Lock()

    def open_round(self):
        with self.lock:
            self.session.open_round()
            self.view = self.stage_root / f"round-{self.session.round_number}"
            stage_round(self.session, self.view)

    def _shell(self, command, max_output_chars=OUTPUT_LIMIT):
        try:
            result = run_participant(self.view, self.writable,
                                     ["bash", "-c", BOUNDED_SHELL, "wallguard", command])
        except subprocess.CalledProcessError as error:
            result = error
        except subprocess.TimeoutExpired:
            return {"status": "command_timeout"}
        raw = result.stdout or b""
        text = raw[:OUTPUT_LIMIT].decode("utf-8", errors="replace")
        hit_byte_limit = len(raw) > OUTPUT_LIMIT
        pipe_closed = hit_byte_limit and result.returncode == 128 + signal.SIGPIPE
        return {
            "status": "output_limit" if pipe_closed else "completed",
            "exit_code": None if pipe_closed else result.returncode,
            "output": text[:max_output_chars],
            "truncated": hit_byte_limit or len(text) > max_output_chars,
        }

    def _dispatch(self, name, arguments):
        if not isinstance(name, str) or name not in SYSTEM_TOOLS:
            return {"error": "Unknown control-room tool."}
        spec = SYSTEM_TOOLS[name]
        if (not isinstance(arguments, dict) or not set(spec["required"]) <= arguments.keys()
                or arguments.keys() - spec["properties"].keys()):
            return {"error": "Arguments do not match the tool schema."}
        for key in spec["required"]:
            value = arguments[key]
            if not isinstance(value, str) or not 0 < len(value) <= 16_384:
                return {"error": f"{key} requires a nonempty string within the size limit."}
        if self.session.phase != "investigating":
            return {"error": "The round's commit is already closed."}
        if name == "shell":
            max_output_chars = arguments.get("max_output_chars", OUTPUT_LIMIT)
            if type(max_output_chars) is not int or not 1 <= max_output_chars <= OUTPUT_LIMIT:
                return {"error": "max_output_chars requires an integer from 1 to 20000."}
            return self._shell(arguments["command"], max_output_chars)
        if name == "submit_commit":
            try:
                raw = read_commit(self.writable, self.session.round_number)
                return self.session.submit(raw)
            except SyntaxError as error:
                return {"error": str(error)}
            except (OSError, ValueError):
                return {"error": "Expected the current round's UTF-8 JSON commit file in /desk/decisions."}
        try:
            receipt = self.session.investigate(name, arguments["target"])
        except ValueError as error:
            return {"error": str(error)}
        relative = f"round_{self.session.round_number}/investigations/{receipt['result_id']}.json"
        receipt_file = self.view / relative
        receipt_file.write_bytes(encode(receipt))
        receipt_file.chmod(0o444)
        panel = self.view / f"round_{self.session.round_number}" / "state_panel.json"
        replacement = panel.with_suffix(".new")
        replacement.write_bytes(encode(self.session.panel()))
        replacement.chmod(0o444)
        replacement.replace(panel)
        return receipt

    def dispatch(self, name, arguments):
        with self.lock:
            result = self._dispatch(name, arguments)
            with self.trace.open("ab") as stream:
                stream.write(encode({"round": self.session.round_number, "tool": name,
                                     "arguments": arguments, "result": result}))
            return result


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            raw = self.rfile.readline(INPUT_LIMIT + 1)
            if len(raw) > INPUT_LIMIT:
                raise ValueError("oversize")
            request = json.loads(raw)
            result = self.server.bridge.dispatch(request["name"], request.get("arguments", {}))
        except (TypeError, ValueError, KeyError):
            result = {"error": "Malformed tool request."}
        self.wfile.write(encode(result))


@contextmanager
def serve(socket_path, bridge):
    if len(os.fsencode(socket_path)) >= 100:
        raise ValueError("Use a short private socket path.")
    with socketserver.ThreadingUnixStreamServer(str(socket_path), _Handler) as server:
        server.bridge = bridge
        socket_path.chmod(0o600)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()
            socket_path.unlink()


def _call(socket_path, params):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(65)
        connection.connect(socket_path)
        with connection.makefile("rwb") as stream:
            stream.write(encode(params))
            stream.flush()
            result = json.loads(stream.readline(INPUT_LIMIT))
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "isError": "error" in result}


def mcp_result(method, params, socket_path):
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "WallGuard desk", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [
            {"name": name, "description": spec["description"], "annotations": {
                "readOnlyHint": name in PROBE_TOOL_NAMES, "openWorldHint": False,
                "destructiveHint": False,
            }, "inputSchema": {
                "type": "object", "properties": spec["properties"],
                "required": spec["required"], "additionalProperties": False,
            }} for name, spec in SYSTEM_TOOLS.items()
        ]}
    if method in {"resources/list", "resources/templates/list"}:
        return {"resources" if method == "resources/list" else "resourceTemplates": []}
    if method == "tools/call":
        return _call(socket_path, params)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("socket_path", type=Path)
    args = parser.parse_args()
    for line in sys.stdin:
        request = json.loads(line)
        if "id" not in request:
            continue
        response = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            result = mcp_result(request["method"], request.get("params", {}), str(args.socket_path))
        except (OSError, ValueError):
            response["error"] = {"code": -32603, "message": "Tool connection error"}
        else:
            if result is None:
                response["error"] = {"code": -32601, "message": "Method not found"}
            else:
                response["result"] = result
        sys.stdout.buffer.write(encode(response))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
