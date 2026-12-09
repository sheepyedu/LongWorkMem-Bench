import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.w11.office import specs
from tasks.w11.review import CREDENTIAL
from tasks.w11.reviews.claude import inspect_native


class TraceScreen(unittest.TestCase):
    def test_standalone_key_shape_and_encrypted_token_substring(self):
        sample = b"sk-" + b"x" * 31
        self.assertIsNotNone(CREDENTIAL.search(b'"' + sample + b'"'))
        self.assertIsNone(CREDENTIAL.search(b'"B64url_' + sample + b'_ciphertext"'))


class NativeToolReview(unittest.TestCase):
    def inspect_attempt(self, *, rejected=True, dispatched=False, omit_result=False, duplicate=False):
        meta = {"session": "session"}
        start = {"type": "system", "subtype": "init", "session_id": meta["session"],
                 "tools": ["mcp__station__" + tool["name"] for tool in specs()]}
        done = {"type": "result", "session_id": meta["session"]}
        args = {"argument": "fixture"}
        use = {"type": "tool_use", "name": "mcp__station__unregistered", "id": "tool-1", "input": args}
        outcome = {"type": "tool_result", "tool_use_id": use["id"], "is_error": rejected,
                   "content": "Tool unavailable"}
        assistant = {"type": "assistant", "message": {"content": [use] * (2 if duplicate else 1)}}
        user = {"type": "user", "message": {"content": [outcome]}}

        def write(path, events):
            path.write_text("".join(json.dumps(event) + "\n" for event in events))

        with TemporaryDirectory() as folder:
            run = Path(folder)
            trace = run / "trace"
            trace.mkdir()
            (run / "native").mkdir()
            write(run / "native/session.jsonl", [])
            desk = [{"event": "tool", "window": 3, "tool": "unregistered", "args": args,
                     "result": {}}] if dispatched else []
            write(trace / "desk.jsonl", desk)
            for window in range(1, 8):
                calls = [assistant] + ([] if omit_result else [user]) if window == 3 else []
                write(trace / f"turn-{window}.jsonl", [start, *calls, done])
            return inspect_native(run, meta, CREDENTIAL)[0][2]

    def test_native_rejection_without_dispatch_is_audited(self):
        window = self.inspect_attempt()
        self.assertEqual(window["tool_counts"], {})
        self.assertEqual(window["calls"][0]["error"],
                         "unregistered native tool rejected before desk dispatch")

    def test_successful_or_dispatched_unregistered_tool_fails(self):
        for flags in ({"rejected": False}, {"dispatched": True}):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, "Unregistered native tool"):
                self.inspect_attempt(**flags)

    def test_missing_result_and_duplicate_id_still_fail(self):
        for flags, message in (({"omit_result": True}, "Incomplete native/desk"),
                               ({"duplicate": True}, "Duplicate tool invocation")):
            with self.subTest(flags=flags), self.assertRaisesRegex(ValueError, message):
                self.inspect_attempt(**flags)
