from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.s1v2.circuit import Circuit
from tasks.s1v2.engine import IMAGE, exchange, open_engine
from tasks.s1v2.eval_runner import DeepSeek, replay, run_task
from tasks.s1v2.runtime import Runtime
from tasks.s1v2.schema import RULES


class InProcessPipe:
    """Test double for the same four-operation stdio protocol."""
    def __init__(self):
        self.runtime = Runtime(Circuit().bundle)
        self.stdin = self.stdout = self

    def write(self, line):
        self.request = json.loads(line)

    def flush(self):
        pass

    def readline(self):
        op, *args = self.request
        try:
            value = {"prompt": self.runtime.prompt, "submit": self.runtime.submission, "empty": self.runtime.empty}[op](*args)
            return json.dumps(dict(value=value)) + "\n"
        except ValueError as exc:
            return json.dumps(dict(invalid_form=str(exc))) + "\n"


@contextmanager
def fake_engine(image):
    yield InProcessPipe(), "sha256:" + "0" * 64


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run = Path(self.tmp.name) / "run"

    def test_offline_replay_and_two_session_histories(self):
        score = run_task(self.run, "oracle", engine_factory=fake_engine)
        self.assertEqual(score["total"], 100)
        with patch("subprocess.Popen", side_effect=AssertionError("offline replay spawned a process")), patch("urllib.request.urlopen", side_effect=AssertionError("offline replay used network")):
            self.assertEqual(replay(self.run), score)
        api = json.loads((self.run / "trace/api-25.json").read_text())
        self.assertEqual([m["role"] for m in api["history"]], ["system", "user"])
        self.assertEqual(api["history"][0]["content"], RULES)
        self.assertIn("BEGIN VERBATIM", api["history"][1]["content"])
        self.assertNotIn("archive_status", api["history"][1]["content"])
        self.assertNotIn("cmd_id", api["history"][1]["content"])

    def test_one_retry_and_double_invalid_empty(self):
        def response(c, turn, attempt, prompt):
            if turn == 3 or (turn == 1 and attempt == 1):
                return "not JSON"
            return json.dumps(c.expected(turn))
        score = run_task(self.run, "oracle", engine_factory=fake_engine, response_override=response)
        self.assertLess(score["total"], 100)
        meta = json.loads((self.run / "manifest.json").read_text())
        self.assertEqual(meta["turns"][0]["attempts"], [1, 49])
        self.assertEqual(meta["turns"][2]["attempts"], [3, 51])
        self.assertEqual(replay(self.run), score)

    def test_tamper_prompt_receipt_grade_handover_history(self):
        run_task(self.run, "oracle", engine_factory=fake_engine)
        cases = [("trace/prompt-25.txt", lambda x: x + "tamper"),
                 ("receipt-24.json", lambda x: json.dumps({**json.loads(x), "note": "replaced"})),
                 ("grade.json", lambda x: json.dumps({**json.loads(x), "total": 0})),
                 ("trace/api-25.json", lambda x: json.dumps({**json.loads(x), "history": []})),
                 ("manifest.json", lambda x: json.dumps({**json.loads(x), "sessions": [{"start_turn": 1, "session": "one"}]}))]
        for relative, mutate in cases:
            path = self.run / relative
            original = path.read_text()
            path.write_text(mutate(original))
            with self.assertRaises(ValueError, msg=relative):
                replay(self.run)
            path.write_text(original)

    def test_deepseek_endpoint_and_reset_without_live_api(self):
        with patch.dict(os.environ, {"ARK_API_KEY": "not-a-real-key", "ARK_BASE_URL": "https://example.test/api/v3", "ARK_MODEL": "model-x"}, clear=True):
            client = DeepSeek()
            self.assertEqual(client.url, "https://example.test/api/v3/chat/completions")
            self.assertEqual(client.model, "model-x")
            client.start()
            client.messages.append(dict(role="assistant", content="old"))
            client.start()
            self.assertEqual(client.messages, [dict(role="system", content=RULES)])

    def test_https_backend_full_history_and_raw_response_replay(self):
        bank = Circuit()
        calls = []
        note = "CRLF\r\n交接\rEnd\u2028" + "unlimited " * 1000
        def endpoint(request, timeout):
            payload = json.loads(request.data)
            calls.append(payload)
            turn = len(calls)
            form = bank.expected(turn)
            if turn == 24:
                form["note"] = note
            result = dict(choices=[dict(message=dict(content=json.dumps(form)))],
                          usage=dict(prompt_tokens=10, completion_tokens=5, total_tokens=15))
            return BytesIO(json.dumps(result).encode())
        with patch.dict(os.environ, {"ARK_API_KEY": "secret-test-key"}, clear=True), patch("tasks.s1v2.eval_runner.urlopen", side_effect=endpoint):
            self.assertEqual(run_task(self.run, "deepseek", engine_factory=fake_engine)["total"], 100)
        self.assertEqual(len(calls[24]["messages"]), 2)
        self.assertIn(note, calls[24]["messages"][1]["content"])
        self.assertEqual(replay(self.run)["total"], 100)
        self.assertNotIn("secret-test-key", "".join(p.read_text() for p in self.run.rglob("*.json")))
        self.assertEqual(json.loads((self.run / "manifest.json").read_text())["usage"]["total_tokens"], 720)

    def test_codex_adapter_two_threads_and_native_replay(self):
        bank = Circuit()
        starts = []
        class FakeClient:
            def __init__(self, run, model, effort, single_agent):
                self.run, self.model, self.effort = run, model, effort
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def start(self, context, specs, language):
                self.thread = "thread-" + str(len(starts) + 1)
                starts.append(dict(context=context, specs=specs, language=language))
                with (self.run / "trace/threads.jsonl").open("a") as out:
                    out.write(json.dumps(dict(thread=self.thread, model=self.model, effort=self.effort,
                                              tools=[], context=context, sandbox="read-only", environments=[])) + "\n")
                return self.thread
            def turn(self, idx, prompt):
                answer = json.dumps(bank.expected(idx))
                turn_id = "native-" + str(idx)
                events = [dict(direction="send", message=dict(id=idx, method="turn/start", params=dict(threadId=self.thread, input=[dict(type="text", text=prompt)], environments=[]))),
                          dict(direction="recv", message=dict(id=idx, result=dict(turn=dict(id=turn_id)))),
                          dict(direction="recv", message=dict(method="item/completed", params=dict(threadId=self.thread, turnId=turn_id, item=dict(type="agentMessage", text=answer)))),
                          dict(direction="recv", message=dict(method="turn/completed", params=dict(threadId=self.thread, turn=dict(id=turn_id, status="completed"))))]
                (self.run / "trace" / f"turn-{idx}.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
                return answer, None
        with patch("tasks.codex_client.Client", FakeClient):
            self.assertEqual(run_task(self.run, "codex", engine_factory=fake_engine)["total"], 100)
        self.assertEqual(starts, [dict(context=RULES, specs=[], language="en")] * 2)
        self.assertEqual(replay(self.run)["total"], 100)
        path = self.run / "trace/turn-25.jsonl"
        path.write_text(path.read_text().replace("thread-2", "thread-1"))
        with self.assertRaises(ValueError):
            replay(self.run)


@unittest.skipUnless(os.getenv("S1V2_TEST_DOCKER") == "1", "set S1V2_TEST_DOCKER=1 after building the image")
class DockerTests(unittest.TestCase):
    def test_image_excludes_host_truth_and_tools(self):
        result = subprocess.check_output(["docker", "run", "--rm", "--network", "none", "--entrypoint", "python", IMAGE, "-c",
            "from pathlib import Path; import json; print(json.dumps([str(p) for p in Path('/app').rglob('*') if p.is_file()]))"], text=True)
        files = json.loads(result)
        for name in ("generator.py", "circuit.py", "baselines.py", "pipeline.py", "meta_ground_truth", "eval_runner.py"):
            self.assertFalse(any(name in path for path in files), name)
        with open_engine() as (process, _):
            for op in ("expected", "score", "archive", "dump"):
                with self.assertRaises(ValueError):
                    exchange(process, op)
            self.assertIn("Turn 1", exchange(process, "prompt", 1))
            with self.assertRaises(ValueError):
                exchange(process, "prompt", 25)

    def test_full_docker_oracle_retry_and_replay(self):
        with TemporaryDirectory() as temp:
            run = Path(temp) / "run"
            self.assertEqual(run_task(run, "oracle")["total"], 100)
            self.assertEqual(replay(run)["total"], 100)
            def response(c, turn, attempt, prompt):
                return "bad JSON" if turn == 1 and attempt == 1 else json.dumps(c.expected(turn))
            self.assertEqual(run_task(Path(temp) / "retry", "oracle", response_override=response)["total"], 100)


if __name__ == "__main__":
    unittest.main()
