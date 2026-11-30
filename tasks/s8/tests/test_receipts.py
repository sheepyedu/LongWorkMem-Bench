import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate, replay
from tasks.s8.orders import PROTOCOL, TOTAL
from tasks.s8.run import IMAGE, engine, order
from tasks.s8.world import MAP, TIDES, contract, fingerprint, site


class Receipts(unittest.TestCase):
    def test_frozen_chart_semantics(self):
        g = Sea()
        g.start(1)
        n, p, h = contract(0)[0]
        g.operate(["sound", h, p])
        target = site(MAP[n][p][0])
        args = ["chart", site(n), p, h, target, *reversed(TIDES)]
        self.assertIn("filed", g.operate([v.upper() for v in args]))
        self.assertEqual(evaluate(g)["items"]["chart"][0]["points"], 2)
        # Latest signed filing is authoritative, and recovery closes survey edits.
        g.operate(["chart", site(n), p, h, target, "ebb"])
        self.assertEqual(evaluate(g)["items"]["chart"][0]["points"], 1)
        g.start(57)
        self.assertIn("error", g.tool("act", {"operations": [args]}))

    def test_deploy_recover_cannot_teleport(self):
        g = Sea()
        g.start(1)
        while not g.look()["ships"]["skiff"]["certified_recorder"]:
            g.operate(["coast", "skiff"])
        where = g.positions["skiff"]
        g.operate(["deploy", "skiff", "Alder-R"])
        g.start(57)
        self.assertIn(
            "error", g.tool("act", {"operations": [["recover", "skiff", "Alder-R"]]})
        )
        while g.positions["skiff"] != where:
            g.operate(["coast", "skiff"])
        g.operate(["recover", "skiff", "Alder-R"])
        self.assertEqual(evaluate(g)["items"]["recovery"][0]["points"], 1)

    def test_real_change_affects_only_marked_sounding(self):
        for s in range(8):
            g = Sea()
            g.start(7 * s + 1)
            n, p, h = contract(s)[10]
            other = next(port for port in MAP[n] if port != p)
            old = [g.tides(n, out, h) for out in (p, other)]
            g.start(57 + s)
            new = [g.tides(n, out, h) for out in (p, other)]
            self.assertEqual(old[0] != new[0], s in (0, 1, 4, 5))
            self.assertEqual(old[1], new[1])

    def test_budget_does_not_make_rounds_for_free(self):
        g = Sea()
        g.start(1)
        r = g.operate(["transect", "skiff", "3"])
        self.assertEqual(len(r["transect"]), 3)
        self.assertEqual(g.left, 24)
        a = g.tool("act", {"operations": [["wait"], ["bad"], ["wait"]]})
        self.assertEqual(a["stopped_at"], 2)
        self.assertEqual(g.left, 23)

    @unittest.skipUnless(os.getenv("S8_DOCKER_TEST"), "opt-in Docker")
    def test_whole_voyage_replay_and_tampered_receipt(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trace = root / "trace"
            trace.mkdir()
            bs = []
            with engine(trace, IMAGE) as desk:
                for i, t in enumerate(range(1, TOTAL + 1), 1):
                    panel = desk.start(t)
                    (trace / f"prompt-{i}.txt").write_text(order(t, panel))
                    b = {
                        "phase": str(t),
                        "index": i,
                        "session": "fixed",
                        "first_tool": desk.seq + 1,
                        "panel_hash": fingerprint(panel),
                    }
                    if t == TOTAL:
                        desk.dispatch(
                            "act",
                            {
                                "operations": [
                                    [
                                        "dispatch",
                                        "Harker-L",
                                        "AMBER",
                                        "tender",
                                        "west",
                                        "low",
                                    ]
                                ]
                            },
                        )
                    b["last_tool"] = desk.seq
                    bs.append(b)
            meta = {
                "protocol": PROTOCOL,
                "status": "complete",
                "blocks": bs,
            }
            (root / "manifest.json").write_text(json.dumps(meta))
            self.assertEqual(replay(root)["score"], 4.5)
            f = trace / "mcp.jsonl"
            row = json.loads(f.read_text())
            row["result"]["receipts"][0]["actual_berth"] = "south"
            f.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(ValueError, "Receipt mismatch"):
                replay(root)


class InputShapes(unittest.TestCase):
    def test_bad_tool_payloads_and_lock(self):
        g = Sea()
        g.start(TOTAL)
        for payload in (None, 1, True, [], {}):
            self.assertIn("error", g.tool("act", payload))
        for op in (
            [],
            [True],
            [{}],
            ["dispatch", "Harker-L", "AMBER", "tender", "north", "low"],
        ):
            self.assertIn("error", g.tool("act", {"operations": [op]}))
            self.assertFalse(g.closed)
        good = ["dispatch", "  harker-l  ", " COBA LT ", "tender", "west", "low"]
        good[2] = "AmBeR"
        self.assertEqual(
            g.tool("act", {"operations": [good]})["receipts"][0]["lab_signature"],
            "received",
        )
        self.assertIn("error", g.tool("act", {"operations": [good]}))


@unittest.skipUnless(os.getenv("S8_DOCKER_TEST"), "opt-in Docker")
class Surface(unittest.TestCase):
    def test_mcp_routes_and_no_privileged_operations(self):
        import subprocess
        import sys

        from tasks.s4.tools import broker

        with (
            TemporaryDirectory() as tmp,
            engine(Path(tmp), IMAGE) as desk,
            broker(desk) as (url, token),
        ):
            desk.start(1)
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]
            for i, name in enumerate(("look", "rubric", "end_state", "init"), 2):
                msgs.append(
                    {
                        "jsonrpc": "2.0",
                        "id": i,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": {}},
                    }
                )
            raw = subprocess.run(
                [sys.executable, "-m", "tasks.s8.interface", url, token],
                input="".join(json.dumps(m) + "\n" for m in msgs),
                text=True,
                capture_output=True,
                check=True,
            ).stdout
            items = list(map(json.loads, raw.splitlines()))
            self.assertEqual(
                {v["name"] for v in items[0]["result"]["tools"]},
                {"look", "act", "notes"},
            )
            self.assertIn("ships", json.loads(items[1]["result"]["content"][0]["text"]))
            for denied in items[2:]:
                self.assertIn(
                    "error", json.loads(denied["result"]["content"][0]["text"])
                )


class ReceiptScoring(unittest.TestCase):
    def test_separate_delivery_components_and_independent_counts(self):
        from tasks.s8.checks import crosscheck

        for gate, colour, at, expected in (
            ("east", "amber", "low", 1),
            ("west", "cobalt", "low", 1),
            ("west", "amber", "ebb", 2),
            ("west", "amber", "low", 3),
        ):
            with self.subTest(gate=gate, colour=colour, tide=at):
                g = Sea()
                g.start(TOTAL)
                a = {
                    "operations": [["dispatch", "Harker-L", colour, "tender", gate, at]]
                }
                result = g.tool("act", a)
                score = evaluate(g)
                self.assertEqual(score["items"]["dispatch"][-1]["points"], expected)
                self.assertEqual(
                    crosscheck(
                        [{"tool": "act", "args": a, "phase": "80", "result": result}],
                        score,
                    ),
                    192,
                )

    def test_noncommissioned_chart_and_unused_notebook_do_not_earn_credit(self):
        g = Sea()
        g.start(1)
        n, p, h = contract(0)[0]
        other = next(port for port in MAP[n] if port != p)
        r = g.operate(["sound", h, other])
        g.operate(["chart", site(n), other, h, r["destination"], *r["navigable"]])
        g.tool(
            "notes",
            {
                "op": "write",
                "name": "claim",
                "text": "The entire atlas was filed successfully.",
            },
        )
        self.assertEqual(evaluate(g)["score"], 0)


class MultilineFiling(unittest.TestCase):
    def test_equivalent_lines_kept_and_later_revision_replaces(self):
        from tasks.s8.checks import crosscheck, filings_from_receipts

        g = Sea()
        g.start(1)
        n, p, h = contract(0)[10]
        sounded = g.operate(["sound", h, p])
        stem = ["chart", site(n), p, h, sounded["destination"]]
        tides = sounded["navigable"]
        rows = [{"phase": "1", "tool": "act", "result": {"receipts": [sounded]}}]

        def submit(batch):
            args = {"operations": batch}
            r = g.tool("act", args)
            rows.append({"phase": "1", "tool": "act", "args": args, "result": r})

        submit([stem + [t] for t in tides] + [["not-an-action"]])
        self.assertEqual(g.filed[n, p, h][1], sorted(tides))
        self.assertEqual(filings_from_receipts(rows)[site(n), p, h][1], sorted(tides))
        crosscheck(rows, evaluate(g))
        submit([stem + [tides[0]]])
        self.assertEqual(g.filed[n, p, h][1], [tides[0]])
        crosscheck(rows, evaluate(g))
        submit([stem + tides, [*stem[:4], site(1), "ebb"]])
        self.assertEqual(g.filed[n, p, h], (site(1), ["ebb"]))
        crosscheck(rows, evaluate(g))
