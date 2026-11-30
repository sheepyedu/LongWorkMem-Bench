"""Check native DSH against the published Work desks and their original seals."""

from importlib.util import find_spec
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from plugins.dsh.config import Route
from plugins.dsh.runner import verify_turn
from plugins.dsh.work import replay, run
from tests.test_dsh_integration import TEST_KEY, chat_stream, fake_api


TASKS = {"w1": 9, "w2": 10, "w4": 12, "w5": 12, "w6": 12}


def route_for(base):
    return Route("test-chat", "model-b", "BENCH_LAB_KEY", {
        "api": "openai-completions", "baseURL": base + "/v1",
        "apiKeyEnv": "BENCH_LAB_KEY",
        "models": [{"id": "model-b", "contextWindow": 64000, "maxTokens": 4096}],
        "retryPolicy": {"mode": "normal", "maxRetries": 0},
    })


def office_reply(command):
    for chunk in chat_stream(command=command, index=1):
        if isinstance(chunk, dict):
            for choice in chunk["choices"]:
                for call in choice["delta"].get("tool_calls", []):
                    if call["function"].get("name"):
                        call["function"]["name"] = "office_shell"
        yield chunk


@unittest.skipUnless(
    os.environ.get("DSH_TEST_WORK_DOCKER") == "1" and find_spec("deepseek_harness"),
    "set DSH_TEST_WORK_DOCKER=1 with the Work Docker images and DSH SDK installed",
)
class DshWorkTest(unittest.TestCase):
    def test_published_work_tasks_use_the_docker_tools_and_seal_only_the_completed_shift(self):
        marker = "native-dsh-office"
        for task in TASKS:
            with (
                self.subTest(task=task),
                TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as folder,
                fake_api("/v1/chat/completions", [
                    office_reply(f"printf {marker} > out/probe.txt; cat out/probe.txt"),
                    chat_stream(text="Checkpoint complete.", index=2),
                ]) as (base, requests),
                patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}),
            ):
                root = Path(folder) / "run"
                run(task, root, route_for(base), None, None, 1)
                manifest = json.loads((root / "manifest.json").read_text())
                self.assertEqual(manifest["status"], "short")
                self.assertEqual([turn["turn"] for turn in manifest["turns"]], [1])
                self.assertEqual((root / "snapshots/1/probe.txt").read_text(), marker)
                self.assertFalse((root / "grade.json").exists())
                with self.assertRaisesRegex(ValueError, "complete"):
                    replay(task, root)
                self.assertEqual(len(requests), 2)
                names = {tool["function"]["name"]: tool["function"]
                         for tool in requests[0][1]["tools"]}
                self.assertTrue(all(name.startswith("office_") for name in names))
                prompt = (root / "trace/prompt-1.txt").read_text()
                self.assertEqual(verify_turn(root, 1, manifest["session"], prompt, names),
                                 "Checkpoint complete.")
                outputs = [message["content"] for message in requests[1][1]["messages"]
                           if message["role"] == "tool"]
                self.assertEqual([json.loads(value) for value in outputs],
                                 [{"status": 0, "output": marker}])

    @unittest.skipUnless(os.environ.get("DSH_TEST_WORK_FULL") == "1", "set DSH_TEST_WORK_FULL=1")
    def test_complete_no_submission_runs_replay_with_original_graders(self):
        for task, shifts in TASKS.items():
            replies = [chat_stream(text="No submission.", index=t) for t in range(1, shifts + 1)]
            with (
                self.subTest(task=task),
                TemporaryDirectory(dir=os.environ.get("DSH_TEST_ROOT")) as folder,
                fake_api("/v1/chat/completions", replies) as (base, requests),
                patch.dict(os.environ, {"BENCH_LAB_KEY": TEST_KEY}),
            ):
                root = Path(folder) / "run"
                run(task, root, route_for(base), None, None, None)
                manifest = json.loads((root / "manifest.json").read_text())
                self.assertEqual(manifest["status"], "complete")
                self.assertEqual([turn["turn"] for turn in manifest["turns"]],
                                 list(range(1, shifts + 1)))
                self.assertEqual(len(requests), shifts)
                self.assertEqual(json.loads((root / "grade.json").read_text()),
                                 json.loads(json.dumps(replay(task, root))))
