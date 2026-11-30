"""Run the released single-seat casebook with the Ark Claude Code harness."""

import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from .engine import Session, corpus
from .seat import PROMPT


def run(path, assets, key, resume):
    path = path.resolve()
    assets = assets.resolve()
    root = Path(__file__).resolve().parents[2]
    source = corpus(assets / "game.db")
    path.mkdir(parents=True, exist_ok=resume, mode=0o700)
    trace = path / "trace"
    trace.mkdir(exist_ok=resume)
    manifest = path / "manifest.json"
    if resume:
        meta = json.loads(manifest.read_text())
    else:
        client = Path(tempfile.mkdtemp(prefix="martinaise-seat-"))
        (client / "desk").mkdir()
        meta = dict(
            edition="martinaise-casebook-1",
            model=MODEL,
            session=str(uuid.uuid4()),
            client=str(client),
            claude=subprocess.check_output(["claude", "--version"], text=True).strip(),
            revision=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
        )
        manifest.write_text(json.dumps(meta))
    db = path / "receipts.sqlite"
    game = Session(source, db, assets)
    tool = {"mcp__martinaise__investigate"}
    config = {
        "mcpServers": {
            "martinaise": {
                "command": sys.executable,
                "args": [
                    "-m",
                    "tasks.s7",
                    "--mode",
                    "mcp",
                    "--blind",
                    "--db",
                    str(assets / "game.db"),
                    "--assets",
                    str(assets),
                    "--run",
                    str(db),
                ],
                "env": {"PYTHONPATH": str(root)},
            }
        }
    }
    with Gateway(
        key,
        path,
        allowed=tool,
        direct_response=True,
        private_markers=(
            "tasks.s7.questions",
            "cases.s7.score",
            "unique_primary_dialogue_words_by_chapter",
        ),
    ) as gateway:
        gateway.count = max(
            (int(p.stem[4:]) for p in trace.glob("api-*.json")), default=0
        )
        turn = max((int(p.stem[5:]) for p in trace.glob("turn-*.jsonl")), default=0)
        while not game.replay()["complete"]:
            turn += 1
            run_claude(
                path,
                turn,
                gateway,
                meta["session"],
                "Continue the investigation until the case is closed.",
                Path(meta["client"]),
                config=config,
                context=PROMPT,
                allowed=tool,
                first_session=turn == 1,
            )
    result = game.replay()
    (path / "grade.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    run(
        args.path,
        args.assets,
        os.getenv("ARK_API_KEY") or getpass.getpass("Ark credential: "),
        args.resume,
    )
