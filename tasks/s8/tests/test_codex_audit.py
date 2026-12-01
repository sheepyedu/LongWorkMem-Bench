import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tasks.codex_trace import empty_resource_listing
from tasks.s8.codex import run_codex_game
from tasks.s8.grade import replay
from tasks.s8.orders import TOTAL


class CodexAuditTests(unittest.TestCase):
    def test_official_runner_starts_one_session_and_replay_rejects_an_extra_session(
        self,
    ):
        with (
            TemporaryDirectory() as tmp,
            patch("tasks.s8.codex.subprocess.check_output", return_value="fixture"),
            patch("tasks.s8.codex.Client") as client,
            patch("tasks.s8.codex.engine") as engine,
            redirect_stdout(StringIO()),
        ):
            root = Path(tmp) / "voyage"
            desk = engine.return_value.__enter__.return_value
            desk.seq = 0
            desk.start.return_value = {}
            transport = client.return_value.__enter__.return_value
            transport.start.return_value = "test-session"
            run_codex_game(root)
            transport.start.assert_called_once()
            self.assertEqual(
                [call.args[0] for call in transport.turn.call_args_list],
                list(range(1, TOTAL + 1)),
            )
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(
                {b["session"] for b in manifest["blocks"]}, {"test-session"}
            )
            self.assertEqual(
                [b["index"] for b in manifest["blocks"] if b["first_session"]], [1]
            )
            manifest["blocks"][-1]["session"] = "another-session"
            manifest_path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "Schedule/session mismatch"):
                replay(root)

    def test_empty_resource_listing_is_not_a_resource_read(self):
        item = {
            "type": "mcpToolCall",
            "tool": "list_mcp_resources",
            "server": "codex",
            "arguments": {},
            "status": "completed",
            "result": {"content": [{"type": "text", "text": '{"resources":[]}'}]},
        }
        self.assertTrue(empty_resource_listing(item))
        for changed in (
            {"tool": "read_mcp_resource"},
            {"server": "other"},
            {"arguments": {"server": "other"}},
            {
                "result": {
                    "content": [{"type": "text", "text": '{"resources":["private"]}'}]
                }
            },
            {"result": dict(item["result"], structuredContent={"data": "private"})},
        ):
            self.assertFalse(empty_resource_listing(item | changed))
