"""Regressions for the vested-lien seat and the native Claude bridge."""

import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid
from copy import deepcopy

from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from tasks.s11.claude import Desk, check_wire, CATALOG, MCP_TOOLS
from tasks.s11.controls import Reader, play
from tasks.s11.game import Town, same
from tasks.s11.law import Law
from tasks.s11.run import engine, init, message
from tasks.s11.tests import TEST_IMAGE
from tasks.s11.seat import BRIEF, TOOLS


class FixTests(unittest.TestCase):
    def test_independent_entries_and_equivalent_civil_names(self):
        t = Town()
        reader = Reader()
        panel = t.start()
        reader.observe(panel)
        t.tool("act", reader.morning(panel))
        pm = t.start()
        reader.observe(pm)
        row = reader.evening(pm)["orders"][0]
        main = {"ticket", "instrument", "title", "exhibit", "action", "station"}
        for keys, accepted, protected in (
            (main, True, False),
            ({"ticket", "guarantor", "reserve_station"}, False, True),
            (set(row), True, True),
        ):
            alt = deepcopy(t)
            submitted = {
                k: "  " + v.upper().replace("-", "_") + "  "
                for k, v in row.items()
                if k in keys
            }
            e = alt.tool("act", {"orders": [submitted]})["events"][0]
            self.assertEqual(e["outcome"] == "accepted", accepted)
            self.assertEqual(e["protective_entry"] == "entered", protected)
        for fields in (
            {"ticket": row["ticket"], "title": row["title"]},
            {"ticket": row["ticket"], "bogus": "no"},
        ):
            self.assertIn("error", t.tool("act", {"orders": [fields]}))
            self.assertFalse(t.closed)
        self.assertTrue(same("Ferry terminal", "FerryTerminal"))
        self.assertFalse(same("CT-01-23-456", "CT-012-3-456"))
        self.assertFalse(same("release or escrow", "release"))
        self.assertFalse(same(None, "release"))

    def test_indirect_archive_and_atomic_read_allowance(self):
        t = Town()
        while t.days < 23:
            t.start()
            if t.days < 23:
                t.close()
        for p, d in t.files.items():
            if "/novations/" in p and d["issued"] <= t.days:
                for r in d["entries"]:
                    for target in [r["predecessor"], *r["between"]]:
                        v = t.tool(
                            "archive",
                            dict(op="list", ticket=target, prefix="Clocktower"),
                        )
                        self.assertIn(p, v["paths"])
                        self.assertEqual(v["reads_left"], 8)
                        self.assertTrue(
                            all(t.release[path] <= t.days for path in v["paths"])
                        )
        self.assertIn(
            "error",
            t.tool(
                "archive", dict(op="read", paths=["charter/foundations", "missing"])
            ),
        )
        self.assertEqual(t.read_count, 0)

    def test_typed_rejections_calendar_and_frozen_replay(self):
        old = Town(interface=1)
        new = Town()
        for window in range(1, 16):
            v1 = old.start()
            v2 = new.start()
            self.assertNotIn("sitting_offset", v1)
            self.assertEqual(
                v2["sitting_offset"], (v2["day"] - 1) % 3 if v2["day"] < 7 else 0
            )
            if window == 1:
                k = v1["docket"][0]["ticket"]
                for field, args in (
                    (
                        "ticket",
                        {"ticket": "missing", "witness": "Keeper", "boat": "Ash"},
                    ),
                    ("witness", {"ticket": k, "witness": "Bell", "boat": "Ash"}),
                    ("boat", {"ticket": k, "witness": "Keeper", "boat": "green"}),
                ):
                    self.assertEqual(
                        old.tool("act", {"orders": [args]})["error"],
                        "Unknown name in the current register.",
                    )
                    self.assertIn(
                        "Unknown " + field, new.tool("act", {"orders": [args]})["error"]
                    )
                    self.assertFalse(new.closed)
                    self.assertEqual(new.attempts, {})
            self.assertEqual(old.close(), new.close())

    def test_each_lien_changes_the_reference_calendar(self):
        t, _, _ = play()
        liens = [(d, r) for d, r in t.law.by_kind["liens"] if t.law.signed(d, r)]
        for issued, row in liens:
            law = Law(t.files)
            k = row["predecessor"]
            d = row["term"][0]
            alternatives = []
            for state in ("open", "held", "passed"):
                law.boards.clear()
                law.titles = (
                    {} if state == "open" else {k: {"custody": state, "day": d - 1}}
                )
                alternatives.append(law.board(row["circuit"], d)[row["register"]])
            self.assertEqual(
                len({tuple(x.values()) for x in alternatives}), 3, row["id"]
            )
        self.assertEqual(len(liens), 17)

    @unittest.skipUnless(
        os.getenv("S11_CLAUDE_TEST"), "requires native Claude Code and Docker"
    )
    def test_native_continuity_and_schema_before_provider(self):
        large_returns = []

        class Offline:
            def open(self, req, timeout):
                q = json.loads(req.data)
                check_wire(req.data)
                end = q["messages"][-1]["role"] == "tool"
                if end and desk.window == 1:
                    large_returns.append(q["messages"][-1]["content"])
                result = {
                    "role": "assistant",
                    "content": "Window settled." if end else None,
                }
                if not end:
                    result["tool_calls"] = [
                        dict(
                            id=f"file-{desk.window}",
                            type="function",
                            function=dict(
                                name="mcp__table__look"
                                if desk.window == 1
                                else "mcp__table__act",
                                arguments="{}" if desk.window == 1 else '{"orders":[]}',
                            ),
                        )
                    ]
                v = {
                    "model": MODEL,
                    "id": f"local-{gw.count}",
                    "choices": [
                        dict(
                            message=result,
                            finish_reason="stop" if end else "tool_calls",
                        )
                    ],
                    "usage": dict(
                        prompt_tokens=8, completion_tokens=3, total_tokens=11
                    ),
                }
                file = io.BytesIO(json.dumps(v).encode())
                file.status = 200
                file.headers = {}
                return file

        with TemporaryDirectory() as tmp, engine(TEST_IMAGE) as rpc:
            p = Path(tmp)
            dest = p / "run"
            (dest / "trace").mkdir(parents=True)
            client = p / "client"
            (client / "desk").mkdir(parents=True)
            desk = Desk(rpc, io.StringIO())
            init(rpc, False)
            sid = str(uuid.uuid4())
            with (
                broker(desk) as (url, token),
                Gateway(
                    "fixture",
                    dest,
                    allowed=CATALOG,
                    model=MODEL,
                    direct_response=True,
                    inspect_body=check_wire,
                ) as gw,
            ):
                gw.opener = Offline()
                config = frozen_mcp(client, url, token, MCP_TOOLS)
                for i in (1, 2):
                    desk.window = i
                    run_claude(
                        dest,
                        i,
                        gw,
                        sid,
                        message(rpc("start", i)),
                        client,
                        config=config,
                        context=BRIEF,
                        allowed=CATALOG,
                        first_session=i == 1,
                        compact_window=100000,
                        compact_percent=65,
                        max_output_tokens=8192,
                    )
                    rpc("close")
                self.assertEqual(desk.seq, 2)
                self.assertEqual(gw.count, 4)
                self.assertEqual(len(large_returns), 1)
                self.assertTrue(
                    large_returns[0].lstrip().startswith("{"), large_returns[0][:180]
                )
                self.assertEqual(json.loads(large_returns[0]), Town().start())
