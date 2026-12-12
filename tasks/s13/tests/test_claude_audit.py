import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tasks.s13.claude_audit import review


class ClaudeReceipts(unittest.TestCase):
    def test_persisted_output_must_match_the_tool_receipt(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            trace = root / "trace"
            trace.mkdir()
            native = root / "native" / "tool-results"
            native.mkdir(parents=True)
            result = {"body": "Published text " * 20000}
            args = {"doc_id": "public-doc"}
            call = "call_s13_attachment"
            pointer = (
                "<persisted-output>\n"
                "Output too large (292.9KB). Full output saved to: "
                f"/bench/session/tool-results/{call}.txt\n\n"
                "Preview:\nPublished text\n</persisted-output>"
            )
            events = [
                {"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "id": call, "name": "mcp__table__read_document",
                     "input": args}]}},
                {"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": call,
                     "content": [{"type": "text", "text": pointer}]}]}},
                {"type": "result", "result": "Read the published document."},
            ]
            (trace / "turn-1.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n")
            record = {"window": 1, "tool": "read_document", "args": args, "result": result}
            (trace / "tools.jsonl").write_text(json.dumps(record) + "\n")
            manifest = {"turns": [{"window": 1}], "model": "local"}
            attachment = native / f"{call}.txt"
            for body in (result, [{"type": "text", "text": json.dumps(result)}]):
                with self.subTest(format=type(body).__name__):
                    attachment.write_text(json.dumps(body))
                    self.assertEqual(review(root, manifest)[1], [])
            attachment.write_text(json.dumps({"body": "altered"}))
            self.assertEqual(review(root, manifest)[1][0]["issue"],
                             "Claude native receipt difference")
            attachment.unlink()
            self.assertEqual(
                review(root, manifest)[1][0]["issue"], "Claude native receipt difference"
            )
            events[1]["message"]["content"][0]["content"][0]["text"] = json.dumps(result)
            (trace / "turn-1.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n")
            self.assertEqual(review(root, manifest)[1], [])
