"""Exercise the real CLI and MCP bridge offline before provider dispatch."""

import io
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
import uuid
from tasks.s4.tools import broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from tasks.s10.claude import ALLOWED, Desk, PRIVATE
from tasks.s10.run import IMAGE, engine
from tasks.s10.seat import BRIEF


class FakeChat:
    def open(self, request, timeout):
        body = json.loads(request.data)
        messages = body["messages"]
        tools = [x["function"]["name"] for x in body.get("tools", [])]
        if set(tools) != ALLOWED:
            raise ValueError("Incorrect participant catalogue")
        msg = {"role": "assistant", "content": "Board observed."}
        end = "stop"
        if messages[-1]["role"] != "tool":
            msg = dict(
                role="assistant",
                content="",
                tool_calls=[
                    dict(
                        type="function",
                        id="apex-lookup",
                        function=dict(name="mcp__table__look", arguments="{}"),
                    )
                ],
            )
            end = "tool_calls"
        reply = dict(
            id="offline-s10",
            model=MODEL,
            choices=[dict(message=msg, finish_reason=end)],
            usage=dict(prompt_tokens=100, completion_tokens=40),
        )
        f = io.BytesIO(json.dumps(reply).encode())
        f.headers = {}
        f.status = 200
        return f


class ClaudeBridgeTests(unittest.TestCase):
    @unittest.skipUnless(
        os.getenv("S10_CLAUDE_TEST") and shutil.which("claude"),
        "requires native Claude Code and Docker",
    )
    def test_real_cli_blind_tools_and_receipt(self):
        with TemporaryDirectory() as tmp, engine(IMAGE) as rpc:
            root = Path(tmp)
            dest = root / "run"
            (dest / "trace").mkdir(parents=True)
            client = root / "client"
            (client / "desk").mkdir(parents=True)
            journal = io.StringIO()
            desk = Desk(rpc, journal)
            rpc("init")
            rpc("start", 1)
            desk.idx = 1
            with (
                broker(desk) as (url, token),
                Gateway(
                    "offline-fixture",
                    dest,
                    allowed=ALLOWED,
                    model=MODEL,
                    private_markers=PRIVATE,
                    direct_response=True,
                ) as gw,
            ):
                gw.opener = FakeChat()
                cfg = {
                    "mcpServers": {
                        "table": {
                            "command": sys.executable,
                            "args": ["-m", "tasks.s10.interface", url, token],
                            "env": {
                                "PYTHONPATH": str(Path(__file__).resolve().parents[3])
                            },
                        }
                    }
                }
                run_claude(
                    dest,
                    1,
                    gw,
                    str(uuid.uuid4()),
                    "Look at the board.",
                    client,
                    config=cfg,
                    context=BRIEF,
                    allowed=ALLOWED,
                    first_session=True,
                    compact_window=100000,
                    compact_percent=65,
                    max_output_tokens=8192,
                )
                self.assertEqual(desk.seq, 1)
                self.assertEqual(json.loads(journal.getvalue())["tool"], "look")
