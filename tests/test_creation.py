"""Public material and transport regressions for the creation tracks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class TestCreation(unittest.TestCase):
    def test_catalogue_without_image_dependencies(self):
        import subprocess
        import sys

        raw = subprocess.check_output(
            [sys.executable, "-S", "-m", "tasks.creation.materials"],
            cwd=Path(__file__).resolve().parents[1],
        )
        self.assertEqual(json.loads(raw), json.loads(Path(__file__).with_name("creation-materials.json").read_text()))

    def test_creation_materials_and_paired_revisions(self):
        from tasks.creation.materials import fingerprints

        from tasks.creation.desk import TASKS

        self.assertEqual(len(TASKS), len(set(TASKS)))
        materials = fingerprints()
        fixture = Path(__file__).with_name("creation-materials.json")
        self.assertEqual(materials, json.loads(fixture.read_text()))
        for task, authorization in (("g1", "W02"), ("d2", "W01")):
            with self.subTest(task=task):
                variants = materials[task]["variants"]
                a, b = variants["A"], variants["B"]
                self.assertEqual(set(a), set(b))
                self.assertEqual({window for window in a if a[window] != b[window]}, {authorization})

    def test_native_receipts_require_exact_tool_denial(self):
        from tasks.creation.audit import _claude_receipts

        result = dict(type="tool_result", tool_use_id="t1", is_error=True,
                      content="<tool_use_error>Error: No such tool available: Missing</tool_use_error>")
        events = [
            dict(type="system", subtype="init", session_id="session", model="test", tools=[]),
            dict(type="assistant", message=dict(content=[dict(type="tool_use", id="t1", name="Missing", input={})])),
            dict(type="user", message=dict(content=[result])),
            dict(type="result", is_error=False),
        ]
        self.assertFalse(_claude_receipts(events, "session", "test", [])[0])
        for change in (dict(is_error=False), dict(content="ok"), dict(tool_use_id="other")):
            events[2]["message"]["content"] = [{**result, **change}]
            with self.assertRaises(ValueError):
                _claude_receipts(events, "session", "test", [])

    def test_native_claude_image_source_annotation(self):
        from tasks.creation.audit import _claude_receipts

        name = "mcp__creation__read_preview"
        picture = dict(type="image", source=dict(type="base64", media_type="image/png", data="YWJj"))
        result = dict(type="tool_result", tool_use_id="t1", content=[picture])
        events = [
            dict(type="system", subtype="init", session_id="session", model="test", tools=[name]),
            dict(type="assistant", message=dict(content=[dict(type="tool_use", id="t1", name=name, input={})])),
            dict(type="user", message=dict(content=[result])),
            dict(type="result", is_error=False),
        ]

        def receipts():
            return _claude_receipts(events, "session", "test", ["read_preview"])[0]

        expected = receipts()
        self.assertEqual(sum(expected.values()), 1)
        label = dict(type="text", text="[Image: source: MCP tool result]")
        for parts in ([picture, label], [label, picture]):
            result["content"] = parts
            self.assertEqual(receipts(), expected)
        for extra in (picture, dict(type="text", text="unverified content"),
                      dict(type="text", text="[Image: source: MCP]\nextra")):
            result["content"] = [picture, extra]
            with self.assertRaises(ValueError):
                receipts()

    def test_local_messages_audit_preserves_tool_calls_and_nullable_cache(self):
        from tasks.w1.gateway import chat_audit

        reply = chat_audit(dict(
            id="m", model="local", stop_reason="tool_use",
            content=[dict(type="tool_use", id="t1", name="read_preview", input={"view": 0})],
            usage=dict(input_tokens=7, output_tokens=3, cache_read_input_tokens=None,
                       cache_creation_input_tokens=None),
        ))
        self.assertEqual(reply["usage"]["total_tokens"], 10)
        choice = reply["choices"][0]
        self.assertEqual(choice["finish_reason"], "tool_calls")
        call, = choice["message"]["tool_calls"]
        self.assertEqual(call["id"], "t1")
        self.assertEqual(json.loads(call["function"]["arguments"]), {"view": 0})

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

        self.assertEqual(list(QUESTIONS), [f"d{i:02d}" for i in range(1, 18)])
        for index, question in enumerate(QUESTIONS.values(), 1):
            with self.subTest(question=question.code):
                task = "d1" if index <= 9 else f"d{index - 8}"
                self.assertEqual(question.task, task)
                adapter = desk.suite(task)
                config = dict(case=question.code, variant="single" if index >= 11 else "A", backend="b0", mode="progressive")
                windows = adapter.windows(config)
                expected_length = 5 if index < 5 else 10 if index in (10, 12, 17) else 8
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
