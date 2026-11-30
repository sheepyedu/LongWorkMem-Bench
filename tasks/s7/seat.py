"""Isolated model seat. The host alone has access to the source archive."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

from .engine import Session, corpus

PROMPT = """You are the lead detective. Play a single investigation through the final
inquest filing. Only the investigate tool interacts with this world. Start with look.
Copy an available action and the current version for each decision. You can travel,
talk, examine text and pictures, consult released files and keep notes. When a filing
opens answer using the evidence available to you. Continue until status is closed."""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--district", action="store_true")
    parser.add_argument("--district-v2", action="store_true")
    parser.add_argument("--district-v3", action="store_true")
    args = parser.parse_args()
    run = args.run.resolve()
    assets = args.assets.resolve()
    # Validate all source files before launching a metered provider.
    source = corpus(assets / "game.db")
    run.mkdir(parents=True, exist_ok=args.resume)
    desk = run / "desk"
    if args.resume:
        sid = (run / "session-id").read_text().strip()
        if not (run / "receipts.sqlite").is_file():
            parser.error("Missing original receipts")
    else:
        desk.mkdir()
        sid = str(uuid.uuid4())
        (run / "session-id").write_text(sid)
    from . import district as old
    from . import district2 as new
    from . import district3 as sealed

    selected = sealed if args.district_v3 else new if args.district_v2 else old
    args.district = args.district or args.district_v2 or args.district_v3

    db = run / "receipts.sqlite"
    if args.resume:
        import sqlite3

        with sqlite3.connect(db) as conn:
            saved_district = (
                conn.execute(
                    "select 1 from sqlite_master where name='district'"
                ).fetchone()
                is not None
            )
            if saved_district:
                edition = (
                    conn.execute("select edition from district")
                    .fetchone()[0]
                    .split("/")[0]
                )
                if args.district and selected.EDITION != edition:
                    parser.error("Requested edition differs from save")
                selected = {d.EDITION: d for d in (old, new, sealed)}[edition]
        if args.district and not saved_district:
            parser.error("Requested district inquiry on a casebook save")
        args.district = saved_district
    game = (
        selected.DistrictSession(selected.Library(source), db, assets)
        if args.district
        else Session(source, db, assets)
    )
    if game.replay()["complete"]:
        print(json.dumps(game.replay()))
        return
    root = Path(__file__).resolve().parents[2]
    config = {
        "mcpServers": {
            "martinaise": {
                "command": sys.executable,
                "args": [
                    "-m",
                    selected.__name__ if args.district else "tasks.s7",
                    "--db",
                    str(assets / "game.db"),
                    "--assets",
                    str(assets),
                    "--run",
                    str(run / "receipts.sqlite"),
                    "--mode",
                    "mcp",
                ],
                "env": {"PYTHONPATH": str(root)},
            }
        }
    }
    argv = [
        "claude",
        "-p",
        "--bare",
        "--model",
        args.model,
        "--strict-mcp-config",
        "--mcp-config",
        json.dumps(config),
        "--settings",
        "{}",
        "--setting-sources",
        "",
        "--tools",
        "",
        "--permission-mode",
        "dontAsk",
        "--allowedTools",
        "mcp__martinaise__investigate",
        "--disable-slash-commands",
        "--output-format",
        "stream-json",
        "--verbose",
        "--system-prompt",
        selected.BRIEF if args.district else PROMPT,
        "--resume" if args.resume else "--session-id",
        sid,
    ]
    env = {
        **os.environ,
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
        "ENABLE_TOOL_SEARCH": "false",
    }
    transcript = run / f"provider-{uuid.uuid4().hex}.jsonl"
    with transcript.open("x") as stream:
        subprocess.run(
            argv,
            cwd=desk,
            env=env,
            input="Continue the investigation.",
            text=True,
            stdout=stream,
            check=True,
        )
    print(json.dumps(game.replay()))


if __name__ == "__main__":
    main()
