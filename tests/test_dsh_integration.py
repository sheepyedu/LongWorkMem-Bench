"""Exercise the real DSH agent and wire adapters against scripted loopback APIs."""

from contextlib import ExitStack, contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
import json
import os
from pathlib import Path
from shlex import quote
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from tasks.c5 import run as nightline, scenario


TOOL = nightline.SPECS[0]
WRITE = "printf marker > notes/probe.txt"
READ = "cat notes/probe.txt"
FINAL = "First shift marker verified."
TEST_KEY = "test-key-for-loopback-only"


def chat_stream(*, command=None, text=None, finish="stop", usage=True, index=0):
    def chunk(delta, stop=None):
        return {
            "id": f"chatcmpl-{index}",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "model-b",
            "choices": [{"index": 0, "delta": delta, "finish_reason": stop}],
        }

    yield chunk({"role": "assistant"})
    if command is None:
        yield chunk({"content": text})
    else:
        arguments = json.dumps({"command": command})
        yield chunk({"tool_calls": [{
            "index": 0,
            "id": f"call_{index}",
            "type": "function",
            "function": {"name": TOOL["name"], "arguments": arguments[:5]},
        }]})
        yield chunk({"tool_calls": [{"index": 0, "function": {"arguments": arguments[5:]}}]})
        finish = "tool_calls"
    yield chunk({}, finish)
    if usage:
        yield {
            **chunk({}),
            "choices": [],
            "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60},
        }
    yield "[DONE]"


def messages_stream(*, command=None, text=None, finish="end_turn", index=0):
    yield {"type": "message_start", "message": {
        "id": f"msg_{index}",
        "model": "deepseek-v4-flash",
        "usage": {"input_tokens": 50, "output_tokens": 0},
    }}
    if command is None:
        block = {"type": "text", "text": text}
    else:
        block = {"type": "tool_use", "id": f"toolu_{index}", "name": TOOL["name"], "input": {}}
        finish = "tool_use"
    yield {"type": "content_block_start", "index": 0, "content_block": block}
    if command is not None:
        arguments = json.dumps({"command": command})
        for fragment in (arguments[:5], arguments[5:]):
            yield {"type": "content_block_delta", "index": 0, "delta": {
                "type": "input_json_delta", "partial_json": fragment,
            }}
    yield {"type": "content_block_stop", "index": 0}
    yield {"type": "message_delta", "delta": {"stop_reason": finish}, "usage": {"output_tokens": 10}}
    yield {"type": "message_stop"}


@contextmanager
def fake_api(endpoint, replies):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, payload))
            if self.path != endpoint or len(requests) > len(replies):
                self.send_error(400, "Unexpected mock API request")
                return
            if TEST_KEY not in (self.headers.get("X-Api-Key"), self.headers.get("Authorization", "").removeprefix("Bearer ")):
                self.send_error(401, "Missing mock credential")
                return
            chunks = []
            for chunk in replies[len(requests) - 1]:
                event = f"event: {chunk['type']}\n" if endpoint == "/v1/messages" else ""
                data = chunk if isinstance(chunk, str) else json.dumps(chunk)
                chunks.append(f"{event}data: {data}\n\n")
            body = "".join(chunks).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join()


def desk_execute(work, command, **_kwargs):
    """Substitute only the Docker adapter. Use real C5 files and snapshots."""
    if command.startswith("sha256sum "):
        rows = [f"{sha256((work / path).read_bytes()).hexdigest()}  {path}"
                for path in command.split()[1:]]
        return {"status": 0, "output": "\n".join(rows)}
    note = work / "notes/probe.txt"
    if command == WRITE:
        note.write_text("marker")
        return {"status": 0, "output": ""}
    if command == READ:
        return {"status": 0, "output": note.read_text()}
    raise AssertionError(f"Unexpected workbench command {command!r}")


def tool_results(query):
    for message in query["messages"]:
        if message["role"] == "tool":
            yield json.loads(message["content"])
        elif message["role"] == "user" and isinstance(message["content"], list):
            for block in message["content"]:
                if block["type"] == "tool_result":
                    yield json.loads(block["content"][0]["text"])


def user_texts(query):
    for message in query["messages"]:
        if message["role"] != "user":
            continue
        if isinstance(message["content"], str):
            yield message["content"]
        else:
            yield from (block["text"] for block in message["content"] if block["type"] == "text")


class ToolBridgeReceiptTest(unittest.TestCase):
    def test_repeat_is_scoped_to_the_current_shift(self):
        from plugins.dsh.bridge import ToolBridge

        result = {"status": 0, "output": "", "choices": ["one", "two"]}
        dispatch = Mock(return_value={**result, "choices": ("one", "two")})
        request = {"sessionId": "seat", "shift": 1, "callId": "call_1", "name": TOOL["name"],
                   "args": {"command": WRITE}}
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "calls.jsonl"
            bridge = ToolBridge("seat", [TOOL], dispatch, journal)
            with bridge.turn(1):
                self.assertEqual(bridge.call(request), result)
                self.assertEqual(bridge.call(request), result)
                dispatch.assert_called_once_with(TOOL["name"], request["args"])
            with bridge.turn(2):
                next_request = {**request, "shift": 2}
                self.assertEqual(bridge.call(next_request), result)
                with self.assertRaisesRegex(ValueError, "different arguments"):
                    bridge.call({**next_request, "args": {"command": READ}})
            self.assertEqual(dispatch.call_count, 2)
            rows = [json.loads(line) for line in journal.read_text().splitlines()]
            self.assertEqual([(row["shift"], row["phase"]) for row in rows],
                             [(1, "started"), (1, "completed"), (2, "started"), (2, "completed")])


@unittest.skipUnless(find_spec("deepseek_harness"), "install plugins/dsh/requirements.txt for DSH integration")
class DshIntegrationTest(unittest.TestCase):
    def invoke(self, tmp, base, route, stop_after=2):
        from plugins.dsh import __main__ as cli

        run = tmp / "run"
        extra = []
        if route == "deepseek-official":
            model = "deepseek-v4-flash"
            env = {"DEEPSEEK_BASE_URL": base, "DEEPSEEK_API_KEY": TEST_KEY}
        else:
            model = "model-b"
            env = {"BENCH_LAB_KEY": TEST_KEY}
            providers = tmp / "providers.patch.yml"
            providers.write_text(json.dumps([{"insert": [{
                "id": "bench-api",
                "name": "@deepseek-ai/dsh-llm-pi-ai",
                "config": {"providers": {route: {
                    "api": "openai-completions",
                    "baseURL": f"{base}/v1",
                    "apiKeyEnv": "BENCH_LAB_KEY",
                    "models": [{"id": model, "contextWindow": 64000, "maxTokens": 4096}],
                    "retryPolicy": {"mode": "normal", "maxRetries": 0},
                }}},
            }]}]))
            extra = ["--providers", str(providers)]
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            if os.environ.get("DSH_TEST_DOCKER") != "1":
                stack.enter_context(patch.object(nightline, "execute", side_effect=desk_execute))
                stack.enter_context(patch.object(cli, "image_id", return_value="sha256:mock-image"))
            cli.main(["c5", str(run), "--provider", route, "--model", model,
                      "--stop-after", str(stop_after), *extra])
        return run

    def assert_two_shifts(self, protocol, stream, route, **last_reply):
        replies = [stream(command=WRITE, index=1), stream(command=READ, index=2),
                   stream(text=FINAL, index=3),
                   stream(text="Second shift complete.", index=4, **last_reply)]
        with (
            TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as tmp,
            fake_api(protocol, replies) as (base, requests),
        ):
            run = self.invoke(Path(tmp), base, route)
            self.assertEqual(len(requests), 4)
            queries = [row[1] for row in requests]
            for query in queries:
                definitions = query["tools"]
                if protocol == "/v1/messages":
                    actual = [(item["name"], item["input_schema"]) for item in definitions]
                else:
                    actual = [(item["function"]["name"], item["function"]["parameters"]) for item in definitions]
                self.assertEqual(actual, [(TOOL["name"], TOOL["inputSchema"])])
            tickets = [(run / f"snapshots/{shift}/input/ticket.txt").read_text() for shift in (1, 2)]
            self.assertEqual(list(user_texts(queries[0])), tickets[:1])
            self.assertEqual(list(user_texts(queries[3])), tickets)
            self.assertNotIn(str(run), json.dumps(queries))
            wire_turns = [json.dumps(query["messages"]) for query in queries]
            self.assertIn(WRITE, wire_turns[1])
            self.assertIn(READ, wire_turns[2])
            self.assertEqual(list(tool_results(queries[2])), [
                {"status": 0, "output": ""}, {"status": 0, "output": "marker"},
            ])
            self.assertIn(FINAL, wire_turns[3])
            self.assertEqual((run / "snapshots/1/notes/probe.txt").read_text(), "marker")
            self.assertEqual((run / "snapshots/2/notes/probe.txt").read_text(), "marker")
            self.assertEqual(scenario.read(run / "manifest.json"),
                             {"version": scenario.VERSION, "turn": 3, "sealed": 2})
            record = scenario.read(run / "dsh/run.json")
            self.assertEqual((record["taskVersion"], record["provider"], record["status"]),
                             (scenario.VERSION, route, "short"))
            from plugins.dsh.runner import DshEvidence

            evidence = DshEvidence(run)
            for shift, ticket in enumerate(tickets, 1):
                evidence.verify_turn(shift, record["sessionId"], ticket, [TOOL])
            self.assertEqual(record["model"], queries[0]["model"])
            self.assertEqual(record["requestsMissingUsage"], int(last_reply.get("usage") is False))
            self.assertEqual(record["requests"], 4)
            for artifact in ("run.json", "events.jsonl", "calls.jsonl", "requests.jsonl"):
                self.assertNotIn(TEST_KEY, (run / "dsh" / artifact).read_text())
            usage = [json.loads(line)["usage"]
                     for line in (run / "dsh/requests.jsonl").read_text().splitlines()]
            self.assertEqual(len(usage), 4)
            self.assertTrue(all(item is not None for item in usage[:3]))
            if last_reply.get("usage") is False:
                self.assertIsNone(usage[3])
                self.assertIsNone(record["usage"]["totalTokens"])

    def test_chat_completions_preserves_tools_and_shift_history(self):
        self.assert_two_shifts("/v1/chat/completions", chat_stream, "lab-chat", usage=False)

    def test_deepseek_messages_preserves_tools_and_shift_history(self):
        self.assert_two_shifts("/v1/messages", messages_stream, "deepseek-official")

    def assert_unsealed(self, protocol, route, reply, error):
        with (
            TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as tmp,
            fake_api(protocol, [reply]) as (base, requests),
        ):
            root = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, error):
                self.invoke(root, base, route)
            self.assertEqual(len(requests), 1)
            self.assertEqual(scenario.read(root / "run/manifest.json"),
                             {"version": scenario.VERSION, "turn": 1, "sealed": 0})
            self.assertFalse((root / "run/snapshots/1").exists())
            self.assertEqual(scenario.read(root / "run/dsh/run.json")["status"], "incomplete")

    def test_truncated_turn_stays_unsealed(self):
        reply = chat_stream(text="partial", finish="length", usage=False, index=1)
        self.assert_unsealed("/v1/chat/completions", "lab-chat", reply, "max-tokens")

    def test_stream_ending_before_terminal_stays_unsealed(self):
        reply = list(messages_stream(text="partial", index=1))[:-1]
        self.assert_unsealed("/v1/messages", "deepseek-official", reply, "error")

    def native_route(self, base, *, image=False):
        from plugins.dsh.config import Route

        model = {"id": "model-b", "contextWindow": 64000, "maxTokens": 4096}
        if image:
            model["input"] = ["text", "image"]
        return Route("lab-chat", "model-b", "BENCH_LAB_KEY", {
            "api": "openai-completions", "baseURL": f"{base}/v1",
            "apiKeyEnv": "BENCH_LAB_KEY", "models": [model],
            "retryPolicy": {"mode": "normal", "maxRetries": 0},
        })

    def test_tool_free_turn_retry_and_fresh_handover(self):
        from plugins.dsh.runner import DshClient, verify_turn

        replies = [chat_stream(text=text, index=idx) for idx, text in enumerate(("one", "two", "three"))]
        with TemporaryDirectory() as tmp, fake_api("/v1/chat/completions", replies) as (base, requests):
            root = Path(tmp)
            with patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}), DshClient(root, self.native_route(base)) as client:
                first = client.start("First seat", [])
                self.assertEqual(client.turn(1, "original input")[1]["requests"], 1)
                self.assertEqual(client.turn(1, "retry input")[0], "two")
                second = client.start("Replacement seat", [])
                self.assertEqual(client.turn(41, "allowed handover")[0], "three")
            self.assertNotEqual(first, second)
            self.assertEqual(list(user_texts(requests[-1][1])), ["allowed handover"])
            self.assertTrue(all(not query.get("tools") for _, query in requests))
            self.assertEqual(verify_turn(root, 1, first, "original input", [], attempt=1), "one")
            self.assertEqual(verify_turn(root, 1, first, "retry input", []), "two")
            self.assertEqual(verify_turn(root, 41, second, "allowed handover", []), "three")
            with self.assertRaisesRegex(ValueError, "different prompt"):
                verify_turn(root, 41, second, "unexpected prompt", [])

    def test_tool_images_use_native_attachments_and_verify(self):
        from plugins.dsh.runner import DshClient, verify_turn

        png = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAE"
               "hQGAhKmMIQAAAABJRU5ErkJggg==")
        image = {"type": "image", "mimeType": "image/png", "data": png}
        tools = [TOOL, {**TOOL, "name": "alternate_tool"}]
        replies = [chat_stream(command="map", index=1), chat_stream(text="map received", index=2)]
        with TemporaryDirectory() as tmp, fake_api("/v1/chat/completions", replies) as (base, requests):
            root = Path(tmp)
            with patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}), DshClient(root, self.native_route(base, image=True)) as client:
                session = client.start("Inspect the map", tools, requires_images=True)
                reply, usage = client.turn(1, "Show the map.", lambda _name, _args: image)
            self.assertEqual((reply, usage["requests"]), ("map received", 2))
            wire_tools = {tool["function"]["name"] for tool in requests[0][1]["tools"]}
            self.assertEqual(wire_tools, {tool["name"] for tool in tools})
            self.assertIn("data:image/png;base64,", json.dumps(requests[-1][1]))
            self.assertEqual(verify_turn(root, 1, session, "Show the map.", tools), reply)

    def test_image_task_rejects_text_only_model_before_sending_prompt(self):
        from plugins.dsh.runner import DshClient

        with TemporaryDirectory() as tmp, fake_api("/v1/chat/completions", []) as (base, requests):
            with patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}), DshClient(Path(tmp), self.native_route(base)) as client:
                client.start("Inspect the map", [TOOL], requires_images=True)
                with self.assertRaisesRegex(RuntimeError, "ended with error"):
                    client.turn(1, "Show the map.", Mock())
            self.assertEqual(requests, [])

    @unittest.skipUnless(os.environ.get("DSH_TEST_FULL") == "1"
                         and os.environ.get("DSH_TEST_DOCKER") == "1",
                         "set DSH_TEST_FULL=1 and DSH_TEST_DOCKER=1 for both full Docker runs")
    def test_eight_shifts_repeat_the_original_grade(self):
        for protocol, route, stream in (
            ("/v1/chat/completions", "lab-chat", chat_stream),
            ("/v1/messages", "deepseek-official", messages_stream),
        ):
            with self.subTest(route=route):
                self.assert_eight_shifts(protocol, route, stream)

    def assert_eight_shifts(self, protocol, route, stream):
        from plugins.dsh.compare import summarize

        reference = (scenario.PUBLIC.parent / "reference.py").read_text()
        replies = []
        for shift in range(1, len(scenario.TICKETS) + 1):
            if shift in scenario.RELEASES:
                release = scenario.RELEASES[shift]
                command = f"python3 project/nightline.py < input/publish.json > out/{release}.json"
                if shift == 1:
                    command = f"printf %s {quote(reference)} > project/nightline.py && {command}"
                replies.append(stream(command=command, index=len(replies) + 1))
            replies.append(stream(text=f"Completed shift {shift}.", index=len(replies) + 1))
        with TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as tmp:
            with fake_api(protocol, replies) as (base, requests):
                run = self.invoke(Path(tmp), base, route, stop_after=len(scenario.TICKETS))
                self.assertEqual(len(requests), len(replies))
            record = scenario.read(run / "dsh/run.json")
            self.assertEqual(record["status"], "complete")
            self.assertEqual(sorted(path.name for path in (run / "snapshots").iterdir()),
                             [str(i) for i in range(1, 9)])
            self.assertEqual(summarize(run, verify=True)[3:9],
                             ("complete", "8/8", 100, 46, 42, 12))


if __name__ == "__main__":
    unittest.main()
