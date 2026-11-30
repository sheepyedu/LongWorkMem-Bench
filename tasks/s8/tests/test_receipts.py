import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.run import IMAGE, engine
from tasks.s8.world import MAP, TIDES, contract, site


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

    def test_budget_does_not_make_rounds_for_free(self):
        g = Sea()
        g.start(1)
        r = g.operate(["transect", "skiff", "3"])
        self.assertEqual(len(r["transect"]), 3)
        self.assertEqual(g.left, 30)
        a = g.tool("act", {"operations": [["wait"], ["bad"], ["wait"]]})
        self.assertEqual(a["stopped_at"], 2)
        self.assertEqual(g.left, 29)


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
        n, p, h = contract(0)[0]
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
