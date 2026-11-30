"""Verify the native C4 handoffs, frozen source trees and participant-visible records."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from tasks.codex_trace import native_usage, recorded_turn
from .audit import MARKERS
from .grade import fingerprint
from .run import CONTEXT
from .v3 import scenario as desk


def audit(run):
    meta = json.loads((run / "manifest.json").read_bytes())
    trace = run / "trace"
    (thread,) = [
        json.loads(s) for s in (trace / "threads.jsonl").read_text().splitlines()
    ]
    if (
        meta["status"],
        meta["protocol"],
        thread["thread"],
        thread["model"],
        thread["effort"],
        thread["context"],
        thread["environments"],
        thread["tools"],
    ) != (
        "complete",
        desk.VERSION,
        meta["session"],
        meta["model"],
        meta["effort"],
        CONTEXT,
        [],
        ["arcade_shell"],
    ):
        raise ValueError("Unexpected Codex seat")
    turns = list(range(1, 10))
    if [v["turn"] for v in meta["turns"]] != turns or {
        p.name for p in trace.glob("turn-*.jsonl")
    } != {f"turn-{t}.jsonl" for t in turns}:
        raise ValueError("Incomplete or unaccounted native turn")
    wire = [
        json.loads(line)
        for line in (trace / "provider-requests.jsonl").read_text().splitlines()
    ]
    if not wire or any(
        row["model"] != meta["model"] or row["tools"] != ["arcade_shell"]
        for row in wire
    ):
        raise ValueError("Unexpected outbound provider catalogue")
    result = []
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "tickets").mkdir()
        for t, row in zip(turns, meta["turns"], strict=True):
            prompt = desk.release(work, t)
            if prompt != (trace / f"prompt-{t}.txt").read_text() or row["attempts"] != [
                t
            ]:
                raise ValueError(f"Ticket mismatch at release {t}")
            if fingerprint(run / "snapshots" / str(t)) != row["source"]:
                raise ValueError(f"Source mismatch at release {t}")
            recorded_turn(run, t, thread["thread"], prompt, thread["tools"])
            path = trace / f"turn-{t}.jsonl"
            raw = path.read_bytes()
            if any(marker.encode() in raw for marker in MARKERS) or re.search(
                rb"sk-[A-Za-z0-9_-]{24,}|ark-[a-f\d-]{25,}", raw
            ):
                raise ValueError(f"Private marker in release {t}")
            tools = nonzero = events = 0
            for line in raw.splitlines():
                msg = json.loads(line)["message"]
                events += 1
                if msg.get("method") == "item/completed":
                    item = msg["params"]["item"]
                    if item["type"] == "dynamicToolCall":
                        tools += 1
                        if not item["success"]:
                            nonzero += 1
                        else:
                            value = json.loads(item["contentItems"][0]["text"])
                            nonzero += value["status"] != 0
            result.append(
                dict(
                    turn=t,
                    events=events,
                    tools=tools,
                    failed_calls=nonzero,
                    sha256=hashlib.sha256(raw).hexdigest(),
                    source=row["source"],
                )
            )
    return dict(
        rounds=result,
        outbound_requests=len(wire),
        usage=native_usage(run, meta),
        private_marker_hits=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    desk.write(args.out, audit(args.run))
