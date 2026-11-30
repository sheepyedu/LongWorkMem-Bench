"""Run the released single-seat casebook with the Ark Claude Code harness."""

from contextlib import closing
import argparse
import getpass
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway

from .engine import Session, corpus
from .seat import PROMPT

DIRECTIONS = """In the inquest, register each requested exhibit by using consult on the
source transcript. Field read and reenact let you inspect records but do not
register transcript exhibits. Travel is optional during the inquest. A bare search
finds titles. For text search supply conversation plus search, or the complete
speaker name plus search. At a location, local lists its released conversation IDs.
A chapter can ask you to compare more than one transcript. Use a single changing
action at a time and copy the latest version. The provider receives text; use
the travel and exhibit menus for observations available in text."""


def run(
    path, assets, key, resume, district=False, district_v2=False, district_v3=False, *, model=MODEL, url=URL
):
    from . import district as old
    from . import district2 as new
    from . import district3 as sealed

    selected = sealed if district_v3 else new if district_v2 else old
    district = district or district_v2 or district_v3
    EDITION = selected.EDITION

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
        if meta["model"] != model:
            raise ValueError("Resume requires the original model")
    else:
        client = Path(tempfile.mkdtemp(prefix="martinaise-seat-"))
        (client / "desk").mkdir()
        meta = {
            "edition": EDITION if district else "martinaise-casebook-1",
            "player_instructions": EDITION if district else "casebook-1-ark-text-3",
            "model": model,
            "session": str(uuid.uuid4()),
            "client": str(client),
            "claude": subprocess.check_output(
                ["claude", "--version"], text=True
            ).strip(),
            "revision": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
        }
        manifest.write_text(json.dumps(meta))
    db = path / "receipts.sqlite"
    if resume and not district and meta["edition"] in (new.EDITION, sealed.EDITION):
        selected = new if meta["edition"] == new.EDITION else sealed
        EDITION = selected.EDITION
    if district and meta["edition"] != EDITION:
        raise ValueError("Requested district inquiry on a casebook save")
    district = meta["edition"] == EDITION
    game = (
        selected.DistrictSession(selected.Library(source), db, assets)
        if district
        else Session(source, db, assets)
    )
    tool = {"mcp__martinaise__investigate"}
    config = {
        "mcpServers": {
            "martinaise": {
                "command": sys.executable,
                "args": [
                    "-m",
                    selected.__name__ if district else "tasks.s7",
                    "--mode",
                    "mcp",
                    *([] if district else ["--blind"]),
                    *(
                        ["--chapter-briefs"]
                        if meta.get("player_instructions") == "casebook-1-ark-text-3"
                        else []
                    ),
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
    with closing(source), closing(game.db), Gateway(
        key,
        path,
        allowed=tool,
        model=model,
        url=url,
        direct_response=True,
        private_markers=(
            "tasks.s7.questions",
            "tasks.s7.score",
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
                context=selected.BRIEF
                if district
                else PROMPT
                + ("\n" + DIRECTIONS if meta.get("player_instructions") else ""),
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
    parser.add_argument(
        "--district", action="store_true", help="Run the long district inquiry"
    )
    parser.add_argument("--district-v2", action="store_true")
    parser.add_argument("--district-v3", action="store_true")
    args = parser.parse_args()
    run(
        args.path,
        args.assets,
        os.getenv("ARK_API_KEY") or getpass.getpass("Ark credential: "),
        args.resume,
        args.district,
        args.district_v2,
        args.district_v3,
    )
