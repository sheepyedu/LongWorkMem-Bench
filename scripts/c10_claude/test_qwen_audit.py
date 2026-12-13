"""Regression for omitted OpenAI-compatible usage details in C10."""
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts.c10_claude.audit import audit

MODEL = "qwen4-35b-a3b"
TOOL = "mcp__workshop__shell"


class QwenAuditTests(unittest.TestCase):
    def test_matches_five_turns_when_optional_cache_usage_is_missing(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"LWM_C10_MODEL": MODEL}):
            run = Path(temp)
            for name in ("trace", "receipts", "artifacts"):
                (run / name).mkdir()
            isolation = {"uid": "65534:65534", "network": "none", "cap_drop": ["ALL"],
                         "mounts": [{"Destination": "/pg", "RW": False}]}
            (run / "receipts/isolation.json").write_text(json.dumps(isolation))
            source = run / "artifacts/source.tar.gz"
            with tarfile.open(source, "w:gz") as archive:
                content = b"synthetic test"
                item = tarfile.TarInfo("fixture.txt")
                item.size = len(content)
                archive.addfile(item, io.BytesIO(content))
            digest = sha256(source.read_bytes()).hexdigest()
            source.rename(source.with_name(digest + ".tar.gz"))
            turns = []
            for stage in range(1, 6):
                prompt = f"Synthetic prompt {stage}"
                (run / "trace" / f"prompt-{stage}.txt").write_text(prompt)
                turns.append({"stage": stage, "source": digest, "binary": None,
                              "context": sha256(prompt.encode()).hexdigest(),
                              "requests": 2 if stage == 1 else 1})
                native = [{"type": "system", "subtype": "init", "tools": [TOOL], "session_id": "fixture"},
                          {"type": "result", "result": "done", "session_id": "fixture"}]
                (run / "trace" / f"turn-{stage}.jsonl").write_text("\n".join(map(json.dumps, native)) + "\n")
                usage = {"prompt_tokens": 100, "completion_tokens": 5, "total_tokens": 105}
                if stage == 2:
                    usage["prompt_tokens_details"] = {"cached_tokens": 20}
                upstream = {"n": stage, "turn": stage, "status": 200,
                            "request": {"model": MODEL, "messages": [{"role": "user", "content": prompt}]},
                            "response": {"model": MODEL, "usage": usage,
                                         "choices": [{"message": {"tool_calls": None}}]}}
                (run / "trace" / f"api-{stage:02}.json").write_text(json.dumps(upstream))
            rejected = {"n": 0, "turn": 1, "status": 400, "failure_kind": "request rejected"}
            (run / "trace/api-00.json").write_text(json.dumps(rejected))
            manifest = {"status": "complete", "task": "c10", "model": MODEL, "turns": turns, "session": "fixture"}
            (run / "manifest.json").write_text(json.dumps(manifest))
            result = audit(run)
            self.assertEqual(len(result), 5)
            self.assertEqual((result[0]["cached"], result[0]["cache_usage_receipts"]), (0, 0))
            self.assertEqual((result[1]["cached"], result[1]["cache_usage_receipts"]), (20, 1))
            failures = json.loads((run / "audit/transport-errors.json").read_text())
            self.assertEqual(failures, [{"n": 0, "turn": 1, "status": 400, "kind": "request rejected"}])
