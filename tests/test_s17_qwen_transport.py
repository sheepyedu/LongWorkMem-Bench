from email.message import Message
import gzip
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from scripts import s17_qwen_transport as adapter
from tasks.s17 import gateway, native
from tasks.s17.scenario import digest
from tasks.s17.protocol import TOOLS


GATE = "http://127.0.0.1:19148/v1"
TOOL = "mcp__metroflow__network_snapshot"


class UnixConnection(HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


class Reply(io.BytesIO):
    def __init__(self, body):
        super().__init__(json.dumps(body).encode())
        self.status = 200
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"
        self.headers["X-Request-ID"] = "mock-shared-gate-receipt"


def request_body():
    return {
        "model": adapter.MODEL,
        "system": "MetroFlow fictional offline fixture",
        "messages": [
            {"role": "user", "content": "Check the map."},
            {"role": "assistant", "content": [
                {"type": "tool_use", "name": TOOL, "id": "fixture-old", "input": {}},
            ]},
            {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "fixture-old", "content": "Fixture result"},
                {"type": "text", "text": "Check the current map."},
            ]},
        ],
        "tools": [
            {"name": TOOL, "input_schema": {"type": "object"}},
            {"name": "outside", "input_schema": {"type": "object"}},
        ],
        "max_tokens": 29,
        "stream": True,
    }


def provider_reply():
    return Reply({
        "id": "fixture-model-response",
        "model": adapter.MODEL,
        "choices": [{
            "finish_reason": "tool_calls",
            "message": {"tool_calls": [{
                "id": "fixture-next", "type": "function",
                "function": {"name": TOOL, "arguments": "{}"},
            }]},
        }],
        "usage": {"prompt_tokens": 20, "completion_tokens": 4,
                  "prompt_tokens_details": {"cached_tokens": 3}},
    })


class TransportTest(unittest.TestCase):
    def exchange(self, route, body, upstream, *, authorized=True):
        # Only the local Unix fixture socket exists. The supplied upstream is a mock.
        with TemporaryDirectory(prefix="s17-qwen-test-") as directory:
            root = Path(directory)
            path = root / "request.sock"
            with adapter.qwen_transport(upstream, GATE):
                transport = native.Gateway("claude", root, lambda: 1, "example-gate-key")
                with gateway.serve(path, gateway.Handler, gateway=transport):
                    connection = UnixConnection(path)
                    try:
                        token = transport.local if authorized else "wrong-test-token"
                        connection.request("POST", route, json.dumps(body).encode(), {
                            "Content-Type": "application/json", "x-api-key": token,
                        })
                        response = connection.getresponse()
                        result = response.status, response.headers["Content-Type"], response.read()
                    finally:
                        connection.close()
            trace = {item.name: gzip.decompress(item.read_bytes()) for item in (root / "wire").iterdir()}
            receipt = json.loads((root / "provider.jsonl").read_text())
        return result, trace, receipt

    def test_chat_completions_share_the_gate_and_archive_actual_request(self):
        upstream = Mock(return_value=provider_reply())
        (status, mime, body), trace, receipt = self.exchange("/v1/messages", request_body(), upstream)
        self.assertEqual((status, mime), (200, "text/event-stream"))
        upstream.assert_called_once()
        actual = upstream.call_args.args[0]
        request = json.loads(actual)
        self.assertEqual(actual, trace["000001.request.json.gz"])
        self.assertEqual(receipt["request_sha256"], digest(actual))
        self.assertEqual(request["model"], adapter.MODEL)
        self.assertEqual(request["max_tokens"], 29)
        self.assertIs(request["stream"], False)
        self.assertNotIn("thinking", request)
        self.assertIs(request["enable_thinking"], False)
        self.assertEqual(request["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual([message["role"] for message in request["messages"]],
                         ["system", "user", "assistant", "tool", "user"])
        self.assertEqual(request["messages"][2]["tool_calls"][0]["id"], "fixture-old")
        self.assertEqual(request["messages"][3]["tool_call_id"], "fixture-old")
        self.assertEqual([tool["function"]["name"] for tool in request["tools"]], [TOOL])
        self.assertEqual(request["tools"][0]["function"]["parameters"], TOOLS["network_snapshot"]["inputSchema"])
        self.assertIn(b"event: content_block_start", body)
        self.assertIn(b"fixture-next", body)
        self.assertEqual(receipt["provider_model"], adapter.MODEL)
        self.assertEqual(receipt["provider_id"], "mock-shared-gate-receipt")
        self.assertEqual(receipt["usage"]["prompt_tokens_details"]["cached_tokens"], 3)
        self.assertEqual(trace["000001.response.gz"], body)
        self.assertNotIn(b"example-gate-key", actual)

    def test_token_count_is_local(self):
        upstream = Mock()
        (status, _, response), trace, receipt = self.exchange(
            "/v1/messages/count_tokens", request_body(), upstream
        )
        upstream.assert_not_called()
        self.assertEqual(status, 200)
        self.assertGreater(json.loads(response)["input_tokens"], 0)
        self.assertFalse(receipt["upstream"])
        self.assertNotIn("000001.request.json.gz", trace)

    def test_denied_route_token_or_tool_never_use_gate(self):
        foreign_tool = request_body()
        foreign_tool["messages"][1]["content"][0]["name"] = "outside"
        for route, body, authorized, expected in (
            ("/v1/responses", request_body(), True, 404),
            ("/v1/messages", request_body(), False, 401),
            ("/v1/messages", foreign_tool, True, 400),
        ):
            with self.subTest(route=route, authorized=authorized, expected=expected):
                upstream = Mock()
                (status, _, _), _, _ = self.exchange(route, body, upstream, authorized=authorized)
                self.assertEqual(status, expected)
                upstream.assert_not_called()

    def test_shared_gate_http_error_is_returned_and_recorded(self):
        headers = Message()
        headers["X-Request-ID"] = "mock-temporary-failure"
        upstream = Mock(side_effect=HTTPError(GATE, 503, "Unavailable", headers, io.BytesIO(b"fixture error")))
        (status, _, _), trace, receipt = self.exchange("/v1/messages", request_body(), upstream)
        self.assertEqual(status, 503)
        self.assertEqual(receipt["provider_id"], "mock-temporary-failure")
        self.assertEqual(trace["000001.error.gz"], b"fixture error")
        upstream.assert_called_once()

    def test_run_checks_admission_and_leaves_native_configuration_in_place(self):
        original_endpoints = native.ENDPOINTS
        original_wire = gateway.wire
        upstream = Mock()
        with (
            patch.object(adapter.acceptance, "verify", side_effect=ValueError("unadmitted")) as verify,
            patch.object(native, "run") as run,
        ):
            with self.assertRaisesRegex(ValueError, "unadmitted"):
                adapter.run("out", "binary", "vault", "receipt", shared_upstream=upstream,
                            gate_base_url=GATE, key="example")
            verify.assert_called_once_with("receipt", "claude", "binary", "vault", None)
            run.assert_not_called()
        with (
            patch.object(adapter.acceptance, "verify", return_value="fixture-fingerprint"),
            patch.object(native, "run") as run,
        ):
            def fake_run(*args, **kwargs):
                self.assertEqual(native.ENDPOINTS["claude"][:2], (GATE, adapter.MODEL))
                self.assertEqual(native.ENDPOINTS["codex"], original_endpoints["codex"])
                self.assertEqual((native.CONTEXT, native.COMPACT, native.WINDOWS), (120_000, 98_000, 80))
                self.assertEqual(args, ("claude", "out", "binary", "vault"))
                self.assertEqual(kwargs, {"key": "example", "resume": True, "admission": "fixture-fingerprint"})
                return {"grade": {"score": 97}, "independent_replay_equal": True}
            run.side_effect = fake_run
            result = adapter.run("out", "binary", "vault", "receipt", shared_upstream=upstream,
                                 gate_base_url=GATE, key="example", resume=True)
            self.assertEqual(result, {"grade": {"score": 97}, "independent_replay_equal": True})
        self.assertIs(native.ENDPOINTS, original_endpoints)
        self.assertIs(gateway.ENDPOINTS, original_endpoints)
        self.assertIs(gateway.wire, original_wire)
        upstream.assert_not_called()


if __name__ == "__main__":
    unittest.main()
