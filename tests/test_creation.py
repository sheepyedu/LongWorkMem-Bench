"""Public material and transport regressions for the creation tracks."""

import base64
from contextlib import nullcontext
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.request import ProxyHandler, Request, build_opener


class TestCreation(unittest.TestCase):
    def test_explicitly_rejected_unavailable_claude_tool_leaves_no_receipt(self):
        from tasks.creation.audit import _claude_receipts

        tool_result = {"type": "tool_result", "tool_use_id": "rejected", "is_error": True,
                       "content": "<tool_use_error>Error: No such tool available: mcp</tool_use_error>"}
        events = [
            {"type": "system", "subtype": "init", "session_id": "s", "model": "qwen", "tools": []},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "mcp", "id": "rejected", "input": {}},
            ]}},
            {"type": "user", "message": {"content": [tool_result]}},
            {"type": "result", "is_error": False},
        ]
        receipts, _ = _claude_receipts(events, "s", "qwen", {})
        self.assertEqual(sum(receipts.values()), 0)
        tool_result.update(is_error=False, content="{}")
        with self.assertRaisesRegex(ValueError, "unexpected native Claude Code tool invocation"):
            _claude_receipts(events, "s", "qwen", {})

    def test_native_claude_image_receipt_matches_mcp_journal(self):
        from collections import Counter
        from tasks.creation.audit import _claude_receipts, _value_hash

        name = "mcp__creation__read_preview"
        image = {"type": "image", "mimeType": "image/png", "data": "eA=="}
        events = [
            {"type": "system", "subtype": "init", "session_id": "s", "model": "qwen", "tools": [name]},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": name, "id": "t", "input": {"view": 0}},
            ]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "eA=="}},
                    {"type": "text", "text": "[Image: source: /bench/reply.png]"},
                ]},
            ]}},
            {"type": "result", "is_error": False},
        ]
        receipts, annotations = _claude_receipts(events, "s", "qwen", {"read_preview"})
        self.assertEqual(receipts, Counter({_value_hash(("read_preview", {"view": 0}, image)): 1}))
        self.assertEqual(annotations, ["[Image: source: /bench/reply.png]"])
        wrong = {**image, "data": "eQ=="}
        self.assertNotEqual(receipts, Counter({_value_hash(("read_preview", {"view": 0}, wrong)): 1}))

    def test_native_messages_preserves_tool_images_and_chat_audit(self):
        from tasks.w1.gateway import Gateway, QWEN4

        allowed = {"mcp__creation__read_preview"}
        image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "eA=="}}
        messages = [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": [image]}]}]
        reply = {"id": "fixture", "model": QWEN4, "type": "message", "role": "assistant",
                 "content": [{"type": "text", "text": "Viewed"}], "stop_reason": "end_turn",
                 "stop_sequence": None, "usage": {"input_tokens": 20, "output_tokens": 2}}
        with TemporaryDirectory() as directory:
            run = Path(directory)
            (run / "trace").mkdir()
            opener = build_opener(ProxyHandler({}))
            with Gateway("fixture", run, allowed=allowed, model=QWEN4, native_messages=True,
                         url="http://127.0.0.1:9/v1/chat/completions") as gateway:
                query = {"model": QWEN4, "messages": messages, "max_tokens": 40}
                upstream = io.BytesIO(json.dumps(reply).encode())
                upstream.status, upstream.headers = 200, {}
                request = Request(gateway.base + "/v1/messages", json.dumps(query).encode(),
                                  {"x-api-key": gateway.token, "Content-Type": "application/json"})
                with patch.object(gateway, "native_request", return_value=nullcontext(upstream)) as forward:
                    with opener.open(request, timeout=5) as response:
                        self.assertEqual(json.load(response), reply)
                url, wire = forward.call_args.args
                self.assertEqual(url, "http://127.0.0.1:9/v1/messages")
                self.assertEqual(json.loads(wire)["messages"], messages)
            record = json.loads((run / "trace/api-0001.json").read_bytes())
            self.assertEqual(record["request"]["messages"][0]["role"], "tool")
            self.assertEqual(record["response"]["usage"]["prompt_tokens"], 20)

    def test_claude_blender_preview_and_mcp_image_response(self):
        from tasks.creation import live
        from tasks.d.d1 import blender_mcp_bridge

        png = b"\x89PNG\r\n\x1a\nfixture"
        with TemporaryDirectory() as directory:
            run = Path(directory)
            image = run / "work/previews/inspect-256/view-00.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(png)
            (run / "manifest.json").write_text(json.dumps({"runtime": {"harness": "claude-code"}}))
            value = blender_mcp_bridge.call(run, {}, "read_preview", {"view": 0})
            self.assertEqual(value, {"type": "image", "data": base64.b64encode(png).decode(),
                                     "mimeType": "image/png"})

            manifest = {"status": "running", "turn": 1, "sealed": 0}
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": "read_preview", "arguments": {"view": 0}}}
            output = io.StringIO()
            with patch.object(live.desk, "load", return_value=manifest), patch.object(
                live, "dispatch", return_value=value
            ), patch("sys.stdin", io.StringIO(json.dumps(request) + "\n")), patch("sys.stdout", output):
                live.serve(run, "d1")
            self.assertEqual(json.loads(output.getvalue())["result"]["content"], [value])

            (run / "manifest.json").write_text(json.dumps({"runtime": {"harness": "manual"}}))
            self.assertEqual(blender_mcp_bridge.call(run, {}, "read_preview", {"view": 0}),
                             {"path": "previews/inspect-256/view-00.png"})

    def test_mcp_text_response_remains_text(self):
        from tasks.creation import live

        manifest = {"status": "running", "turn": 1, "sealed": 0}
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "desk_shell", "arguments": {"command": "pwd"}}}
        output = io.StringIO()
        with patch.object(live.desk, "load", return_value=manifest), patch.object(
            live, "dispatch", return_value={"status": 0, "output": "/workspace"}
        ), patch("sys.stdin", io.StringIO(json.dumps(request) + "\n")), patch("sys.stdout", output):
            live.serve(Path("unused"), "d1")
        block = json.loads(output.getvalue())["result"]["content"][0]
        self.assertEqual(block["type"], "text")
        self.assertEqual(json.loads(block["text"]), {"status": 0, "output": "/workspace"})

    def test_creation_materials_and_paired_revisions(self):
        from tasks.creation.materials import fingerprints

        materials = fingerprints()
        fixture = Path(__file__).with_name("creation-materials.json")
        self.assertEqual(materials, json.loads(fixture.read_text()))
        for task, authorization in (("g1", "W02"), ("d2", "W01")):
            with self.subTest(task=task):
                variants = materials[task]["variants"]
                a, b = variants["A"], variants["B"]
                self.assertEqual(set(a), set(b))
                self.assertEqual({window for window in a if a[window] != b[window]}, {authorization})

    def test_creation_budget_stop_keeps_observations(self):
        from types import SimpleNamespace
        from tasks.creation import desk
        from tasks.creation.grading import Check, grade
        from tasks.protocol import G1_SCORING

        manifest = dict(
            task="g1", scoring_version=G1_SCORING, status="budget_stopped",
            windows=["W01", "W02"], blocks=[{"index": 1, "window": "W01"}], targets=[1, 2],
            image="fixture", config={}, runtime={"harness": "control"},
        )
        adapter = SimpleNamespace(evaluate=lambda *_: [
            Check("W01", "READY", "game", "engineering", True, True, 10, True, "launch"),
            Check("W02", "LATER", "game", "rule", True, False, 90, False, "state"),
        ])
        with TemporaryDirectory() as tmp:
            run = Path(tmp)
            desk.write(run / "manifest.json", manifest)
            with patch.object(desk, "suite", return_value=adapter), patch.object(desk, "verify"):
                result = grade(run, manifest)
        self.assertIsNone(result["total"])
        self.assertFalse(result["valid"])
        self.assertEqual(result["observed_points"], 10)
        self.assertEqual(result["unreached_windows"], ["W02"])

    def test_public_3d_questions_and_their_signed_briefs(self):
        from tasks.creation import desk
        from tasks.d.d1.questions import QUESTIONS

        self.assertEqual(list(QUESTIONS), [f"d{i:02d}" for i in range(1, 11)])
        for index, question in enumerate(QUESTIONS.values(), 1):
            with self.subTest(question=question.code):
                task = "d2" if index == 10 else "d1"
                self.assertEqual(question.task, task)
                adapter = desk.suite(task)
                config = dict(case=question.code, variant="A", backend="b0", mode="progressive")
                windows = adapter.windows(config)
                expected_length = 5 if index < 5 else 8 if index < 10 else 10
                self.assertEqual(windows, [f"W{i:02d}" for i in range(1, expected_length + 1)])
                self.assertIn(question.opening, adapter.ticket(config, 1))
                if task == "d1":
                    self.assertTrue(question.lock)
                    self.assertNotIn(question.lock, adapter.ticket(config, len(windows)))

    def test_snapshot_survives_work_edits_and_detects_tampering(self):
        from tasks.creation import desk
        from tasks.creation.run import prepare

        with TemporaryDirectory() as directory:
            run = Path(directory) / "run"
            manifest = prepare(run, "g1", dict(case="core", mode="one-click"), dict(harness="manual"))
            prompt = desk.release(run, manifest)
            self.assertEqual((run / "work/input/ticket.md").read_text(), prompt)
            work = run / "work/game/index.html"
            work.write_text("sealed content")
            with patch.object(desk, "image_id", side_effect=lambda image: image):
                desk.seal(run, manifest)
            work.write_text("later work")
            desk.verify(run, manifest)
            snapshot = run / "snapshots/1/game/index.html"
            self.assertEqual(snapshot.read_text(), "sealed content")
            snapshot.write_text("tampered snapshot")
            with self.assertRaisesRegex(ValueError, "Snapshot 1 differs from its seal"):
                desk.verify(run, manifest)

    def test_codex_adapter_respects_image_option(self):
        from tasks.creation import live

        for images in (False, True):
            with self.subTest(images=images), TemporaryDirectory() as directory:
                run = Path(directory)
                (run / "trace").mkdir()
                runtime = dict(model="fixture", effort="low", tool_specs=[])
                manifest = dict(runtime=runtime, config=dict(images=images))
                with patch.object(live, "Client") as client_class, patch.object(
                    live, "recorded_turn", return_value="done"
                ):
                    client = client_class.return_value.__enter__.return_value
                    client.start.return_value = "fixture-session"
                    client.turn.return_value = ("done", None)
                    with live.codex(run, manifest, {}) as turn:
                        self.assertEqual(turn(1, "work order"), dict(session="fixture-session"))
                    self.assertEqual(client.turn.call_args.kwargs, dict(image_results=images))
                self.assertEqual((run / "trace/reply-1.txt").read_text(), "done")
