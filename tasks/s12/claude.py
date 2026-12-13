"""Play the formal court with one Claude Code session and a host-side DeepSeek relay."""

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
from .game import Game
from .grade import grade
from .scoring import VERSION
from .native_run import BRIEF, gates, write
from .public_text import attend
from .public_tools import TOOLS
from .transport import ContainerSeat

CATALOG = {
    "mcp__table__" + t["name"]: (t["description"], t["inputSchema"]) for t in TOOLS
}
PRIVATE = (
    "tasks.s12.grade",
    "oracle-17217",
    "D1.1",
    "D2.1",
    "D2.3",
    "D3.1",
    "D4.1",
    "D5.1",
    "correct_prefix",
    "exploration_records",
    "historical_hits",
    "experiment_ceiling",
    "s12-namelesslaw-v",
)


def inspect_wire(body):
    request = json.loads(body)
    if request["model"] != MODEL:
        raise ValueError("Unexpected model")
    tools = [t["function"] for t in request.get("tools", ())]
    if tools and (
        len(tools) != len(CATALOG)
        or {t["name"]: (t["description"], t["parameters"]) for t in tools} != CATALOG
    ):
        raise ValueError("Unexpected tool catalogue")


class Desk:
    def __init__(self, game, log):
        self.game, self.log = game, log
        self.lock = Lock()

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in CATALOG:
                raise ValueError("Unknown player tool")
            game = self.game
            index, epoch, turn = len(game.journal), game.epoch, game.table.board.turn
            result = game.dispatch(name, args)
            print(
                json.dumps(
                    dict(
                        index=index,
                        epoch=epoch,
                        turn=turn,
                        tool=name,
                        args=args,
                        result=result,
                    ),
                    ensure_ascii=False,
                ),
                file=self.log,
                flush=True,
            )
            return result


def run(dest, provider_cmd):
    root = Path(__file__).resolve().parents[2] / "docs/results/s12/v5"
    revision, cert = gates(root)
    dest = dest.resolve()
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    sid = str(uuid.uuid4())
    meta = dict(
        seed=17217,
        model=MODEL,
        harness="claude-code",
        edition=VERSION,
        epoch_boundary=True,
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        session=sid,
        revision=revision,
        source_tree=cert["source_tree"],
        public_image=cert["images"]["public"],
        status="running",
        turns=[],
        compact_window=100000,
        compact_percent=65,
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            ContainerSeat(meta["public_image"]) as seat,
            native_client(dest, sid) as client,
            (trace / "tools.jsonl").open("x") as log,
        ):
            game = Game(service=seat.request)
            with (
                broker(Desk(game, log)) as (url, token),
                Gateway(
                    "host-command" if provider_cmd else os.environ["ARK_API_KEY"],
                    dest,
                    allowed=CATALOG,
                    model=MODEL,
                    url=URL,
                    timeout=240,
                    direct_response=True,
                    private_markers=PRIVATE,
                    inspect_body=inspect_wire,
                ) as gw,
            ):
                if provider_cmd:
                    gw.opener = CommandTransport(provider_cmd)
                specs = [
                    {**t, "_meta": {"anthropic/maxResultSizeChars": 250000}}
                    for t in TOOLS
                ]
                config = frozen_mcp(client, url, token, specs, recover_errors=True)
                while game.phase != "finished":
                    idx = len(meta["turns"]) + 1
                    epoch = game.epoch
                    game.assigned_epoch = epoch
                    prompt = attend(epoch)
                    (trace / f"prompt-{idx}.txt").write_text(prompt)
                    row = dict(
                        index=idx,
                        epoch=epoch,
                        first_request=gw.count + 1,
                        first_call=len(game.journal),
                    )
                    meta["turns"].append(row)
                    write(dest / "manifest.json", meta)
                    run_claude(
                        dest,
                        idx,
                        gw,
                        sid,
                        prompt,
                        client,
                        config=config,
                        context=BRIEF,
                        allowed=CATALOG,
                        first_session=idx == 1,
                        compact_window=meta["compact_window"],
                        compact_percent=meta["compact_percent"],
                        max_output_tokens=8192,
                    )
                    row.update(
                        end_epoch=game.epoch,
                        last_request=gw.count,
                        calls=len(game.journal) - row["first_call"],
                    )
                    write(dest / "manifest.json", meta)
                    print(
                        f"E{epoch:02} to E{game.epoch:02}, {gw.count} requests and {len(game.journal)} tool calls",
                        flush=True,
                    )
            if len(game.finished) != 24:
                raise ValueError("Incomplete parliament")
            write(dest / "grade.json", grade(game))
        meta["status"] = "complete"
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--provider-command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    run(args.dest, args.provider_command)
