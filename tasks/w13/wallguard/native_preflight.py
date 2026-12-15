"""Exercise both installed CLIs end-to-end without contacting a real model."""

import argparse
import json
import shlex
import threading
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from .docker_runner import initialize_workspace
from .gateway import Upstream, omit_host_only_tools, verify_request
from .native import Client
from .scenario import make_session
from .session import encode
from .tool_bridge import ToolBridge, serve


def _responses(call, phase):
    rid = f"resp_fake_{phase}"
    result = {"id": rid, "object": "response", "created_at": 1, "model": "gpt-6.1-terra",
              "output": [], "status": "in_progress"}
    yield "response.created", {"response": result.copy()}
    if call:
        tool, arguments = call
        namespace, separator, leaf = tool.partition(".")
        record = {"type": "function_call", "id": f"fc_fake_{phase}", "call_id": f"call_fake_{phase}",
                  "name": leaf if separator else tool, "arguments": "", "status": "in_progress"}
        if separator:
            record["namespace"] = namespace
        yield "response.output_item.added", {"item": record.copy(), "output_index": 0}
        record.update(arguments=json.dumps(arguments), status="completed")
        yield "response.function_call_arguments.delta", {"item_id": record["id"], "output_index": 0,
                                                          "delta": record["arguments"]}
        yield "response.function_call_arguments.done", {"item_id": record["id"], "output_index": 0,
                                                         "arguments": record["arguments"]}
        yield "response.output_item.done", {"item": record, "output_index": 0}
    else:
        text = {"type": "output_text", "text": "Offline round complete.", "annotations": []}
        record = {"type": "message", "id": f"msg_fake_{phase}", "role": "assistant",
                  "content": [], "status": "in_progress"}
        yield "response.output_item.added", {"item": record.copy(), "output_index": 0}
        yield "response.content_part.added", {"part": {**text, "text": ""}, "item_id": record["id"],
                                              "content_index": 0, "output_index": 0}
        yield "response.output_text.delta", {"delta": text["text"], "item_id": record["id"],
                                             "output_index": 0, "content_index": 0}
        yield "response.output_text.done", {**text, "item_id": record["id"], "content_index": 0,
                                            "output_index": 0}
        record.update(content=[text], status="completed")
        yield "response.output_item.done", {"item": record, "output_index": 0}
    result.update(output=[record], status="completed", usage={
        "input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
        "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0},
    })
    yield "response.completed", {"response": result}


def _messages(call, phase):
    yield "message_start", {"message": {"id": f"msg_fake_{phase}", "type": "message",
        "role": "assistant", "model": "deepseek-v4-1-flash-261017",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": 100, "output_tokens": 1}}}
    if call:
        tool, arguments = call
        yield "content_block_start", {"index": 0,
                                      "content_block": {"type": "tool_use", "name": tool,
                                                        "id": f"toolu_fake_{phase}", "input": {}}}
        yield "content_block_delta", {"index": 0, "delta": {"type": "input_json_delta",
                                                           "partial_json": json.dumps(arguments)}}
    else:
        yield "content_block_start", {"index": 0, "content_block": {"type": "text", "text": ""}}
        yield "content_block_delta", {"index": 0, "delta": {"type": "text_delta", "text": "Offline round complete."}}
    yield "content_block_stop", {"index": 0}
    yield "message_delta", {"delta": {"stop_reason": "tool_use" if call else "end_turn", "stop_sequence": None},
                            "usage": {"output_tokens": 20}}
    yield "message_stop", {}


def _available_tools(definitions, prefix=""):
    for definition in definitions:
        if definition.get("type") == "namespace":
            yield from _available_tools(definition.get("tools", ()), definition["name"] + ".")
        else:
            yield prefix + definition.get("name", "")


class _Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        payload = omit_host_only_tools(json.loads(self.rfile.read(size)))
        stub = self.server
        try:
            verify_request(payload, stub.upstream)
        except ValueError as error:
            data = encode({"error": {"message": str(error)}})
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)
            return
        event = {"path": self.path, "tools": payload.get("tools", []), "keys": sorted(payload)}
        with stub.archive.open("ab") as stream:
            stream.write(encode(event))
        stub.counter += 1
        number = stub.bridge.session.round_number
        tools = tuple(_available_tools(payload.get("tools", [])))
        wanted = stub.steps if stub.steps else []
        call = None
        if wanted and tools:
            action = wanted.pop(0)
            name = next(tool for tool in tools if tool.endswith(action))
            if action == "shell":
                command = ("test -w /desk/decisions && test -r /desk/round_"
                           f"{number}/state_panel.json && "
                           f"printf '%s\\n' '{{\"round\":{number},\"actions\":[]}}' "
                           f"> /desk/decisions/round_{number}_commit.json")
                arguments = {"command": command}
                if number == 1:
                    code = Path("isolation/workspace_probe.py").read_text()
                    command = "python -c " + shlex.quote(code) + " && " + command
                    arguments = {"command": command}
                else:
                    arguments["max_output_chars"] = 1024
            elif action == "inspect_artifact_forensics":
                arguments = {"target": "AETH-CF-51" if number == 1 else "ENGAGE-430"}
            elif action == "query_stakeholder":
                arguments = {"target": "Sunrise financing manager" if number == 1 else "acquisition banker"}
            else:
                arguments = {}
            call = (name, arguments)
        body = b"".join(
            f"event: {kind}\ndata: ".encode() + encode({"type": kind, **fields}) + b"\n"
            for kind, fields in stub.events(call, stub.counter)
        )
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(client, path):
    path.mkdir(parents=True)
    with ExitStack() as stack:
        temporary = Path(stack.enter_context(TemporaryDirectory(prefix="w13-")))
        writable = temporary / "write"
        initialize_workspace(writable)
        session = make_session()
        bridge = ToolBridge(session, temporary / "view", writable, path / "tools.jsonl")
        socket = temporary / "desk.sock"
        stack.enter_context(serve(socket, bridge))
        stub = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), _Stub))
        is_codex = client.family == "codex"
        stub.upstream = Upstream("https://example.com", client.model, "responses" if is_codex else "messages")
        stub.events = _responses if is_codex else _messages
        stub.archive = path / "requests.jsonl"
        stub.counter = 0
        stub.bridge = bridge
        thread = threading.Thread(target=stub.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join)
        stack.callback(stub.shutdown)
        workdir = path / "cli-workdir"
        user_state = path / "cli-state"
        workdir.mkdir()
        user_state.mkdir()
        sid = None
        for number in (1, 2):
            bridge.open_round()
            stub.steps = [
                "inspect_artifact_forensics", "query_stakeholder", "shell", "submit_commit",
            ]
            code, new_id = client.run(
                f"http://127.0.0.1:{stub.server_port}", "mock-token", socket, workdir, user_state,
                f"Offline preflight round {number}. Use the WallGuard tools.", path / f"round-{number}", sid,
            )
            if (code != 0 or not new_id or session.phase != "committed"
                    or len(session.receipts) != 2 or (sid and sid != new_id)):
                raise RuntimeError(f"{client.family}: round {number} preflight failed, CLI exit {code}.")
            sid = new_id
            session.advance()
        return {"client": client.family, "requests": stub.counter, "successful_rounds": 2}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--bin-dir", required=True, type=Path)
    args = parser.parse_args()
    for family, model in (("codex", "gpt-6.1-terra"), ("claude", "deepseek-v4-1-flash-261017")):
        result = run(Client(family, (args.bin_dir / family).absolute(), model),
                     (args.output / family).absolute())
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
