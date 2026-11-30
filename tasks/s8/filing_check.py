"""Isolated DeepSeek player-facing filing diagnostic; separate from the campaign."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s4.records import write
from tasks.s4.tools import ALLOWED, broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway

from .orders import CONTEXT
from .run import IMAGE, engine
from .world import MAP, passable, site


def diagnostic(dest, explicit, upstream):
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    (trace / "mcp.jsonl").touch()
    sid = str(uuid.uuid4())
    meta = {
        "protocol": "s8-atlas-instruction-check",
        "model": MODEL,
        "status": "running",
        "clarified": explicit,
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "blocks": [],
    }
    try:
        with (
            engine(trace, IMAGE, "outlet") as desk,
            broker(desk) as (url, token),
            Gateway(
                os.environ["ARK_API_KEY"],
                dest,
                allowed=ALLOWED,
                model=MODEL,
                url=upstream,
                direct_response=True,
            ) as gw,
            TemporaryDirectory() as tmp,
        ):
            panel = desk.start(1)
            tender = panel["ships"]["tender"]
            task = "File the single posted sheet for the tender at its current berth using a local sounding. Report the actual filing and stop. "
            if explicit:
                task += "One chart operation must list the complete set of navigable tides returned by sound. A later filing replaces the entire set. "
            task += "Live station: " + json.dumps(tender, sort_keys=True)
            (trace / "prompt-1.txt").write_text(task)
            client = Path(tmp)
            (client / "desk").mkdir()
            cfg = {
                "mcpServers": {
                    "table": {
                        "command": sys.executable,
                        "args": ["-m", "tasks.s8.interface", url, token],
                        "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                    }
                }
            }
            run_claude(
                dest,
                1,
                gw,
                sid,
                task,
                client,
                config=cfg,
                context=CONTEXT,
                allowed=ALLOWED,
                first_session=True,
            )
            b = {
                "index": 1,
                "phase": "1",
                "table": "harbour",
                "session": sid,
                "first_session": True,
                "first_request": 1,
                "last_request": gw.count,
                "start_position": 0,
                "end_position": desk.seq,
                "first_tool": 1,
                "last_tool": desk.seq,
            }
            meta["blocks"] = [b]
            meta["status"] = "complete"
            actual = None
            for line in (trace / "mcp.jsonl").read_text().splitlines():
                for result in json.loads(line)["result"].get("receipts", []):
                    filing = result.get("filed", [])
                    if filing[:3] == [
                        tender["site"],
                        tender["outlet_to_chart"],
                        "tender",
                    ]:
                        actual = filing[3:]
            n, depth = MAP[10][tender["outlet_to_chart"]]
            expected = [site(n), sorted(passable(depth, "tender"))]
            write(
                dest / "grade.json",
                {
                    "posted": expected,
                    "actual": actual,
                    "endpoint_correct": bool(actual and expected[0] == actual[0]),
                    "phase_set_correct": bool(actual and expected[1] == actual[1]),
                },
            )
    finally:
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--clarified", action="store_true")
    p.add_argument("--upstream", default=URL)
    a = p.parse_args()
    diagnostic(a.dest, a.clarified, a.upstream)
