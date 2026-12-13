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
from tasks.s10.claude import ALLOWED, Desk, PRIVATE, frozen_mcp, check_wire_catalogue
from tasks.s10.run import IMAGE, engine
from tasks.s10.seat import BRIEF, TOOLS


class FakeChat:
    def __init__(self):
        self.requests = 0

    def open(self, request, timeout):
        body = json.loads(request.data)
        tools = [x["function"]["name"] for x in body.get("tools", [])]
        if set(tools) != ALLOWED:
            raise ValueError("Incorrect participant catalogue")
        msg = {"role": "assistant", "content": "Board observed."}
        end = "stop"
        self.requests += 1
        if self.requests > 64:
            raise ValueError("Unexpected extra requests in offline fixture")
        # A resumed CLI can group a tool receipt before the latest user text.
        if self.requests % 2:
            msg = dict(
                role="assistant",
                content="",
                tool_calls=[
                    dict(
                        type="function",
                        id=f"apex-lookup-{self.requests}",
                        function=dict(name="mcp__table__look", arguments="{}"),
                    )
                ],
            )
            end = "tool_calls"
        reply = dict(
            id=f"offline-s10-{self.requests}",
            model=MODEL,
            choices=[dict(message=msg, finish_reason=end)],
            usage=dict(prompt_tokens=100, completion_tokens=40),
        )
        f = io.BytesIO(json.dumps(reply).encode())
        f.headers = {}
        f.status = 200
        return f


class ClaudeBridgeTests(unittest.TestCase):
    def test_changed_description_rejected_before_forwarding(self):
        payload = {
            "tools": [
                {
                    "function": {
                        "name": "mcp__table__" + t["name"],
                        "description": t["description"],
                        "parameters": t["inputSchema"],
                    }
                }
                for t in TOOLS
            ]
        }
        check_wire_catalogue(json.dumps(payload).encode())
        payload["tools"][0]["function"]["description"] += "changed"
        with self.assertRaisesRegex(ValueError, "catalogue changed"):
            check_wire_catalogue(json.dumps(payload).encode())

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
                cfg = frozen_mcp(client, url, token)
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

    @unittest.skipUnless(
        os.getenv("S10_CLAUDE_PAIR_TEST") and shutil.which("claude"),
        "requires native Claude Code and Docker for 32 offline turns",
    )
    def test_continuous_and_cold_native_replay(self):
        from unittest.mock import patch
        from tasks.s10.claude import run
        from tasks.s10.claude_audit import audit
        from tasks.s10.replay import replay
        from tasks.s10.scoring import SCORING

        with TemporaryDirectory() as tmp, patch(
            "tasks.s10.claude.CommandTransport", side_effect=lambda _: FakeChat()
        ):
            root = Path(tmp)
            continuous = root / "continuous"
            sessions = []
            for dest, parent in ((continuous, None), (root / "cold", continuous)):
                run(dest, provider_cmd=["offline-fixture"], takeover_from=parent)
                report = audit(dest)
                self.assertEqual(report["faults"], [])
                self.assertEqual(report["scoring_version"], SCORING)
                meta = json.loads((dest / "manifest.json").read_text())
                sessions.append(meta["thread"])
                self.assertEqual(len(report["windows"]), 8 if parent else 24)
                league, score = replay(dest)
                self.assertEqual(score["edition"], SCORING)
                self.assertEqual(score["total"], 0)
                if parent:
                    self.assertEqual(league.history, baseline)
                else:
                    baseline = league.history
            self.assertNotEqual(*sessions)
