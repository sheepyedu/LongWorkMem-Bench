"""Codex-specific replay invariants, independent of network and login."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from tasks import codex_bench

from tasks.codex_bench import native_usage, recorded_turn, specs_for, verify_threads
from tasks.codex_client import Client


class CodexReplayTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)
        self.trace = self.run / "trace"
        self.trace.mkdir()
        self.rows = []
        self.log(
            "send",
            id=1,
            method="turn/start",
            params=dict(
                threadId="first", input=[dict(type="text", text="R1")], environments=[]
            ),
        )
        self.log("recv", id=1, result=dict(turn=dict(id="turn")))
        self.event(
            "item/tool/call",
            dict(tool="office_shell", arguments={}, callId="call"),
            id=8,
        )
        output = dict(success=True, contentItems=[dict(type="inputText", text="123")])
        self.log("send", id=8, result=output)
        self.event(
            "item/completed",
            dict(
                item=dict(
                    type="dynamicToolCall",
                    id="call",
                    tool="office_shell",
                    arguments={},
                    **output,
                )
            ),
        )
        self.event("item/completed", dict(item=dict(type="agentMessage", text="done")))
        self.event("turn/completed", dict(turn=dict(id="turn", status="completed")))

    def log(self, direction, **message):
        self.rows.append(dict(direction=direction, message=message))

    def event(self, method, params, **kw):
        self.log(
            "recv",
            method=method,
            params=dict(threadId="first", turnId="turn", **params),
            **kw,
        )

    def replay(self, thread="first"):
        (self.trace / "turn-1.jsonl").write_text(
            "".join(json.dumps(x) + "\n" for x in self.rows)
        )
        return recorded_turn(self.run, 1, thread, "R1", ["office_shell"])

    def test_unicode_line_separators_inside_native_message(self):
        text = "first\u0085second\u2028third\u2029last"
        for row in self.rows:
            item = row["message"].get("params", {}).get("item", {})
            if item.get("type") == "agentMessage":
                item["text"] = text
        (self.trace / "turn-1.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.rows)
        )
        self.assertEqual(recorded_turn(self.run, 1, "first", "R1", ["office_shell"]), text)
        self.assertEqual(native_usage(self.run, {"turns": [{"attempts": [1]}]})["tool_calls"], 1)

    def test_round_trip_and_fresh_thread(self):
        self.assertEqual(self.replay(), "done")
        with self.assertRaises(ValueError):
            self.replay("old-thread")

    def test_native_creation_tools_require_an_explicit_staged_desk(self):
        self.event("item/completed", dict(item=dict(
            type="mcpToolCall", server="creation", tool="canvas_view", status="completed"
        )))
        self.rows.insert(-1, self.rows.pop())
        with self.assertRaises(ValueError):
            self.replay()
        with self.assertRaises(ValueError):
            recorded_turn(self.run, 1, "first", "R1", ["office_shell", "canvas_view"])
        self.assertEqual(recorded_turn(
            self.run, 1, "first", "R1", ["office_shell", "canvas_view"], creation_mcp=True
        ), "done")
        with self.assertRaises(ValueError):
            recorded_turn(self.run, 1, "first", "R1", ["office_shell"], creation_mcp=True)

    def test_altered_tool_output_rejected(self):
        self.rows[3]["message"]["result"]["contentItems"] = []
        with self.assertRaises(ValueError):
            self.replay()

    def test_missing_completion_rejected(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.replay()

    def test_reused_handover_session_rejected(self):
        row = dict(model="x", effort="low", tools=[], thread="same")
        (self.trace / "threads.jsonl").write_text((json.dumps(row) + "\n") * 2)
        with self.assertRaises(ValueError):
            verify_threads(self.run, dict(model="x", effort="low"), "s1", [1, 41])

    def test_interrupted_dispatched_turn_counts_usage_without_a_release(self):
        (self.trace / "threads.jsonl").write_text(json.dumps({"thread": "active"}) + "\n")
        for idx, thread in ((1, "active"), (2, "active"), (3, "unrelated")):
            total = {"totalTokens": idx * 11, "inputTokens": idx * 10, "outputTokens": idx,
                     "cachedInputTokens": 0, "reasoningOutputTokens": 0}
            rows = [
                {"direction": "send", "message": {"method": "turn/start", "params": {"threadId": thread}}},
                {"direction": "recv", "message": {"method": "item/tool/call"}},
                {"direction": "recv", "message": {"method": "thread/tokenUsage/updated",
                    "params": {"threadId": thread, "tokenUsage": {"total": total}}}},
            ]
            (self.trace / f"turn-{idx}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        meta = {"turns": [{"attempts": [1]}], "status": "technical_failure"}
        measured = native_usage(self.run, meta)
        self.assertEqual((measured["unsealed_attempts"], measured["tool_calls"], measured["inputTokens"]),
                         ([2], 2, 20))
        meta["status"] = "complete"
        self.assertEqual(native_usage(self.run, meta)["tool_calls"], 1)
        meta["status"] = "technical_failure"
        partial = self.trace / "turn-2.jsonl"
        partial.write_text(partial.read_text().splitlines(keepends=True)[0])
        sparse = native_usage(self.run, meta)
        self.assertEqual(sparse["missing_usage_attempts"], [2])
        self.assertNotIn("inputTokens", sparse)

    def test_usage_is_cumulative_per_session(self):
        for idx, (thread, n) in enumerate([("a", 21), ("a", 45), ("b", 19)], 1):
            total = dict(
                inputTokens=n,
                cachedInputTokens=0,
                totalTokens=n + 1,
                outputTokens=1,
                reasoningOutputTokens=0,
            )
            row = dict(
                message=dict(
                    method="thread/tokenUsage/updated",
                    params=dict(threadId=thread, tokenUsage=dict(total=total)),
                )
            )
            (self.trace / f"turn-{idx}.jsonl").write_text(json.dumps(row) + "\n")
        meta = dict(turns=[dict(attempts=[i]) for i in (1, 2, 3)])
        self.assertEqual(native_usage(self.run, meta)["inputTokens"], 64)
        (self.trace / "turn-3.jsonl").write_text("")
        result = native_usage(self.run, meta)
        self.assertEqual(result["missing_usage_attempts"], [3])
        self.assertNotIn("inputTokens", result)


class CodexThreadConfigTest(unittest.TestCase):
    def test_docker_write_permissions_survive_shift_changes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "trace").mkdir()
            client = Client(root)
            client.desk = tmp
            client.rpc = Mock(
                return_value=dict(
                    model=client.model,
                    instructionSources=[],
                    reasoningEffort="low",
                    thread=dict(id="session"),
                )
            )
            for task in ("c1", "c1", "w1", "s1", None):
                client.start("contract", specs_for(task) if task else [])
                cfg = client.rpc.call_args.args[1]
                self.assertEqual(cfg["environments"], [])
                self.assertFalse(cfg["allowProviderModelFallback"])
                self.assertEqual(
                    cfg["sandbox"], "workspace-write" if task else "read-only"
                )
                self.assertEqual("developerInstructions" in cfg, bool(task))


class S1DispatchTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name).resolve() / "run"

    def test_default_run_uses_current_native_runner_and_its_defaults(self):
        self.assertCountEqual([s["name"] for s in specs_for("s1")], [
            "s1v2_inbox_list", "s1v2_inbox_read", "s1v2_notes", "s1v2_submit_window",
        ])
        with patch("tasks.s1v2.eval_runner.run_task", return_value={}) as launch, patch("builtins.print"):
            codex_bench.main(["s1", str(self.run)])
            launch.assert_called_once_with(self.run)
            codex_bench.main(["s1", str(self.run), "--model", "fixture", "--effort", "high"])
            launch.assert_called_with(self.run, model="fixture", effort="high")
        self.assertFalse(self.run.exists())

    def test_current_offline_replay_and_version_rejection(self):
        from tasks.s1v2.eval_runner import run_task
        from tasks.s1v2.tests.test_runner import fake_engine

        grade = run_task(self.run, "oracle", engine_factory=fake_engine)
        self.assertEqual(grade["scoring"], "s1v2-closedloop-score/3.4")
        with patch("builtins.print") as output:
            codex_bench.main(["s1", str(self.run), "--replay"])
            self.assertEqual(json.loads(output.call_args.args[0]), grade)
        with self.assertRaisesRegex(ValueError, "Selected task"):
            codex_bench.replay(self.run, selected_task="c1")
        path = self.run / "manifest.json"
        manifest = json.loads(path.read_text())
        path.write_text(json.dumps(dict(manifest, task_id="s1")))
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            codex_bench.replay(self.run)
        path.write_text(json.dumps(dict(manifest, scoring="s1v2-closedloop-score/3.3")))
        with self.assertRaisesRegex(ValueError, "Manifest protocol"):
            codex_bench.replay(self.run)

    def test_archived_codex_two_session_replay(self):
        # A deliberately invalid answer and retry yield a blank receipt each turn.
        trace = self.run / "trace"
        trace.mkdir(parents=True)
        meta = dict(task_id="s1", model="fixture", effort="low", language="en",
                    harness="codex-app-server", seed=codex_bench.PUBLIC_SEED,
                    variant=codex_bench.PUBLIC_VARIANT, protocol=codex_bench.PROTOCOL,
                    status="complete", backend="docker", limit=None, turns=[])
        circuit = codex_bench.Circuit(meta["seed"], meta["variant"], 10, 2, 2, version=3, language="en")
        (trace / "threads.jsonl").write_text("".join(
            json.dumps(dict(thread=t, model="fixture", effort="low", tools=[])) + "\n"
            for t in ("first", "second")
        ))
        for turn in range(1, 81):
            attempts = [turn, turn + 80]
            meta["turns"].append(dict(turn=turn, session="first" if turn <= 40 else "second",
                                      attempts=attempts))
            for idx in attempts:
                (trace / f"turn-{idx}.jsonl").touch()
            (trace / f"prompt-{turn}.txt").write_text(circuit.prompt(turn, "handover", ""))
            receipt = circuit.receipt(turn, {}, "handover")
            (self.run / f"receipt-{turn}.json").write_text(json.dumps(receipt))
        (self.run / "manifest.json").write_text(json.dumps(meta))
        with patch.object(codex_bench, "recorded_turn", return_value="invalid"), \
                patch.object(codex_bench, "native_usage", return_value={}):
            grade = codex_bench.replay(self.run, selected_task="s1")
        self.assertEqual(grade["total"], 0)
        self.assertEqual(len(grade["desks"]), 10)
