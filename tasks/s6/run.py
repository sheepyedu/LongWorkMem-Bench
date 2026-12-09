"""One continuous Claude Code season; the host alone advances windows and grades."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from tasks.protocol import PUBLIC_SEED
from tasks.s4.tools import broker
from tasks.s5.run import write
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway

from .desk import Desk
from .input_contract import CURRENT_INPUT, guidance, rules
from .score import (
    CENTURY_VERSION,
    FESTIVAL_VERSION,
    MASTERS_VERSION,
    TOUR_VERSION,
    VERSION,
    grade,
    restore,
)
from .tools import FESTIVAL_ALLOWED


def window_prompt(desk):
    prompt = f"Window {desk.game.round}/{desk.game.length}. Play this window to closure. Consult new postings and update your notebook as useful. Stop when closed."
    if desk.game.masters:
        prompt = (
            f"Window {desk.game.round}/{desk.game.length}. "
            "Complete this window. After a blind closes, finish reflection using notes before ending your reply."
        )
    if desk.game.festival:
        if desk.game.century and desk.game.round > 76:
            prompt += (
                " Consult the stewards and account for your registered restrictions."
            )
        else:
            prompt += " Read this window's bulletin with read_file and consider its optional counter before acting."
    return prompt


def run(path, resume=False, *, model=MODEL, upstream=URL, key=None):
    if key is None:
        key = os.environ["ARK_API_KEY"]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if resume:
        meta = json.loads((path / "manifest.json").read_text())
        if meta["revision"] != revision or meta["model"] != model or meta["status"] == "complete":
            raise ValueError("Requires an incomplete original revision")
        desk = restore(path)
        desk.root = path
        client = Path((path / "client-location").read_text())
    else:
        path.mkdir(mode=0o700, parents=True, exist_ok=False)
        (path / "trace").mkdir()
        (path / "trace/table.jsonl").touch()
        client = Path(tempfile.mkdtemp(prefix="club-seat-"))
        (client / "desk").mkdir()
        (path / "client-location").write_text(str(client))
        meta = dict(
            seed=PUBLIC_SEED,
            edition=CENTURY_VERSION,
            input_version=CURRENT_INPUT,
            revision=revision,
            session=str(uuid.uuid4()),
            status="running",
            model=model,
            thinking="disabled",
            harness="Claude Code",
            claude=subprocess.check_output(["claude", "--version"], text=True).strip(),
        )
        desk = Desk(PUBLIC_SEED, path, input_version=CURRENT_INPUT)
    write(path / "manifest.json", meta)
    try:
        with (
            broker(desk) as (url, token),
            Gateway(
                key,
                path,
                allowed=FESTIVAL_ALLOWED,
                model=model,
                url=upstream,
                direct_response=True,
                private_markers=(
                    CENTURY_VERSION,
                    FESTIVAL_VERSION,
                    MASTERS_VERSION,
                    TOUR_VERSION,
                    VERSION,
                    "tasks.s6.score",
                ),
            ) as gw,
        ):
            gw.count = max(
                (int(p.stem[4:]) for p in (path / "trace").glob("api-*.json")),
                default=0,
            )
            config = {
                "mcpServers": {
                    "table": {
                        "command": sys.executable,
                        "args": ["-m", "tasks.s6.tools", url, token, "--festival"],
                        "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                    }
                }
            }
            turn = max(
                (int(p.stem[5:]) for p in (path / "trace").glob("turn-*.jsonl")),
                default=0,
            )
            while True:
                if desk.game.closed and not desk.reflection_due:
                    if desk.game.round == desk.game.length:
                        break
                    desk.next_round()
                turn += 1
                prompt = window_prompt(desk)
                (path / "trace" / f"prompt-{turn}.txt").write_text(prompt)
                run_claude(
                    path,
                    turn,
                    gw,
                    meta["session"],
                    prompt,
                    client,
                    config=config,
                    context=rules(desk.input_version) + guidance(desk.input_version),
                    allowed=FESTIVAL_ALLOWED,
                    first_session=turn == 1,
                )
                write(path / "partial.json", {**grade(desk), "completedWindows": desk.game.round - int(not desk.game.closed or desk.reflection_due)})
        result = grade(restore(path))
        if not result["complete"]:
            raise ValueError("Incomplete season")
        write(path / "grade.json", result)
        meta["status"] = "complete"
        shutil.rmtree(client)
        (path / "client-location").unlink()
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        write(path / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume", action="store_true")
    group.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        print(json.dumps(grade(restore(args.path)), indent=2))
    else:
        run(args.path, args.resume)
