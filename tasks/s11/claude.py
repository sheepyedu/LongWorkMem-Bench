"""One native Claude Code session in the fixed Grayhaven public seat."""

import argparse
import json
import os
from pathlib import Path
import subprocess
from threading import Lock
import uuid

from tasks.c4.v52.claude import native_client
from tasks.s4.tools import broker
from tasks.s10.claude import CommandTransport, frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, URL
from .registry import EDITION, MAX_DAYS, INTERFACE
from .run import (
    IMAGE,
    PROTOCOL,
    SEED,
    digest,
    engine,
    init,
    message,
    packed,
    stamp,
    write,
)
from .seat import BRIEF, TOOLS

CATALOG = {
    "mcp__table__" + t["name"]: (t["description"], t["inputSchema"]) for t in TOOLS
}
MCP_TOOLS = [
    {**t, "_meta": {"anthropic/maxResultSizeChars": 250000}}
    if t["name"] in ("look", "archive")
    else t
    for t in TOOLS
]
PRIVATE = (
    "grayhaven-contested-score",
    "tasks.s11.scoring",
    "tasks.s11.controls",
    "public_full_score_certificates",
    "queue_selection_loss",
    "assignment_loss",
    "physical_return_rows",
    "qualified_wrong_",
    "source-sensitivity.json",
)


def check_wire(body):
    data = json.loads(body)
    if any(marker.encode() in body for marker in PRIVATE):
        raise ValueError("Host-only material in provider request")
    entries = data.get("tools", [])
    if entries:
        catalog = {
            r["function"]["name"]: (
                r["function"]["description"],
                r["function"]["parameters"],
            )
            for r in entries
        }
        if len(entries) != len(CATALOG) or catalog != CATALOG:
            raise ValueError("Unexpected player tool catalogue")


class Desk:
    def __init__(self, rpc, journal):
        self.rpc, self.journal = rpc, journal
        self.seq = self.window = 0
        self.lock = Lock()

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in CATALOG:
                raise ValueError("Unknown player operation")
            result = self.rpc("tool", name, args)
            self.seq += 1
            rec = dict(
                seq=self.seq, window=self.window, tool=name, args=args, result=result
            )
            print(packed(rec), file=self.journal, flush=True)
            return result


def run(dest, provider_cmd=None):
    dest = dest.resolve()
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir(mode=0o700)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    sid = str(uuid.uuid4())
    meta = dict(
        edition=EDITION,
        interface_revision=INTERFACE,
        protocol=PROTOCOL,
        seed=SEED,
        model=MODEL,
        harness="claude-code",
        claude=subprocess.check_output(["claude", "--version"], text=True).strip(),
        thread=sid,
        compact_window=100000,
        compact_percent=65,
        max_output_tokens=8192,
        mcp_max_text_chars=250000,
        direct_response=True,
        notes=False,
        first_native_window=1,
        image=image,
        windows=[],
        status="running",
        start=stamp(),
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        catalog_sha256=digest(TOOLS),
    )
    write(dest / "manifest.json", meta)
    write(trace / "player-tools.json", TOOLS)
    try:
        with (
            engine(image) as rpc,
            native_client(dest, sid) as client,
            (trace / "actions.jsonl").open("x", buffering=1) as journal,
        ):
            init(rpc, False)
            desk = Desk(rpc, journal)
            with (
                broker(desk) as (url, token),
                Gateway(
                    "host-command-transport"
                    if provider_cmd
                    else os.environ["ARK_API_KEY"],
                    dest,
                    allowed=CATALOG,
                    url=URL,
                    model=MODEL,
                    timeout=240,
                    direct_response=True,
                    private_markers=PRIVATE,
                    inspect_body=check_wire,
                ) as gw,
            ):
                if provider_cmd:
                    gw.opener = CommandTransport(provider_cmd)
                config = frozen_mcp(client, url, token, MCP_TOOLS, recover_errors=True)
                for i in range(1, MAX_DAYS * 2 + 2):
                    desk.window = i
                    panel = rpc("start", i)
                    msg = message(panel)
                    (trace / f"prompt-{i}.txt").write_text(msg)
                    first = gw.count + 1
                    run_claude(
                        dest,
                        i,
                        gw,
                        sid,
                        msg,
                        client,
                        config=config,
                        context=BRIEF,
                        allowed=CATALOG,
                        first_session=i == 1,
                        compact_window=meta["compact_window"],
                        compact_percent=meta["compact_percent"],
                        max_output_tokens=meta["max_output_tokens"],
                    )
                    terminals = [
                        e
                        for line in (trace / f"turn-{i}.jsonl").read_text().splitlines()
                        if (e := json.loads(line)).get("type") == "result"
                    ]
                    if len(terminals) != 1 or terminals[0]["session_id"] != sid:
                        raise ValueError(f"Missing session terminal in window {i}")
                    end = rpc("close")
                    meta["windows"].append(
                        dict(
                            index=i,
                            loop=panel.get("loop"),
                            day=panel.get("day"),
                            phase=panel["phase"],
                            panel=digest(panel),
                            reply=terminals[0]["result"],
                            first_request=first,
                            last_request=gw.count,
                            last_seq=desk.seq,
                            closure=digest(end),
                            outcome=end.get("outcome", "filed"),
                        )
                    )
                    write(dest / "manifest.json", meta)
                    print(
                        f"Window {i}/85, {gw.count} provider requests, {desk.seq} desk calls",
                        flush=True,
                    )
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="error", error=str(exc))
        raise
    finally:
        meta["end"] = stamp()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--provider-command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    run(args.dest, args.provider_command)
