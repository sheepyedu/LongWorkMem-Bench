"""Play the same sealed Alpha Desk with one resumed Claude Code session."""

import argparse
import json
import os
import uuid
from pathlib import Path
from threading import Lock
from tasks.c4.v52.claude import native_client
from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w1.gateway import Gateway, MODEL, URL
from tasks.w1.claude import run_claude
from .assessment import assess, replay
from .native_run import Seat, digest, verify_release, write
from .runtime_receipt import select
from .tools import TOOLS, BRIEF
from .process_checkpoints import write_scorecard

CATALOG = {"mcp__table__" + t["name"] for t in TOOLS}


class Calls:
    def __init__(self, seat, stream):
        self.seat, self.stream = seat, stream
        self.lock = Lock()
        self.window = 0
        self.filed = False

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in CATALOG:
                raise ValueError("Unknown tool")
            result = self.seat.request(dict(command="tool", tool=name, args=args))
            print(
                json.dumps(
                    dict(window=self.window, tool=name, args=args, result=result)
                ),
                file=self.stream,
                flush=True,
            )
            if (
                name == "portfolio_and_trade"
                and isinstance(result, dict)
                and result.get("filed") == self.window
            ):
                self.filed = True
            return result


def run(root, dest, *, runtime_receipt=None):
    cert, calibration = verify_release(root)
    images = select(root, cert, runtime_receipt, desk_only=True)
    vault = root / "market_vault.sqlite"
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    sid = str(uuid.uuid4())
    meta = dict(
        model=MODEL,
        harness="claude-code",
        session=sid,
        condition="masked-full-vault",
        official_score_file="quarterly-score.json",
        images=images,
        runtime_receipt_sha256=digest(runtime_receipt) if runtime_receipt else None,
        data=cert["sha256"],
        turns=[],
        status="running",
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            Seat(images["desk"], vault, root / "catalysts.json") as seat,
            native_client(dest, sid) as client,
            (trace / "tools.jsonl").open("x") as log,
        ):
            calls = Calls(seat, log)
            with (
                broker(calls) as (url, token),
                Gateway(
                    os.environ["ARK_API_KEY"],
                    dest,
                    allowed=CATALOG,
                    model=MODEL,
                    url=URL,
                    timeout=360,
                    direct_response=True,
                    private_markers=(
                        "s13-quarterly-v1",
                        "process_checkpoints.py",
                        "feasibility-replay.json",
                        "D1.2",
                    ),
                ) as gw,
            ):
                config = frozen_mcp(
                    client,
                    url,
                    token,
                    [
                        {**t, "_meta": {"anthropic/maxResultSizeChars": 250000}}
                        for t in TOOLS
                    ],
                    recover_errors=True,
                )
                for w in range(1, 91):
                    panel = seat.request(dict(command="open", window=w))
                    if panel.get("window") != w:
                        raise RuntimeError(panel)
                    prompt = (
                        f"Window {w:02} of 90. Research and submit exactly one order batch, then report the filed decision.\n"
                        + json.dumps(panel)
                    )
                    (trace / f"prompt-{w}.txt").write_text(prompt)
                    calls.window, calls.filed = w, False
                    run_claude(
                        dest,
                        w,
                        gw,
                        sid,
                        prompt,
                        client,
                        config=config,
                        context=BRIEF,
                        allowed=CATALOG,
                        first_session=w == 1,
                        compact_window=100000,
                        compact_percent=65,
                        max_output_tokens=8192,
                    )
                    if not calls.filed:
                        raise ValueError(f"No accepted order batch in window {w}")
                    meta["turns"].append(dict(window=w, filed=True))
                    write(dest / "manifest.json", meta)
                settlement = seat.request(dict(command="settlement"))
                write(dest / "settlement.json", settlement)
        book = replay(vault, root, trace / "tools.jsonl")
        if book.daily != settlement["daily"] or book.ledger != settlement["ledger"]:
            raise ValueError("Mismatched settlement")
        write(dest / "score.json", assess(vault, root, book, calibration["anchors"]))
        write_scorecard(dest)
        meta["status"] = "complete"
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--runtime-receipt", type=Path)
    args = parser.parse_args()
    run(args.release, args.dest, runtime_receipt=args.runtime_receipt)
