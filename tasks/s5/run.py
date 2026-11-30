"""Claude Code tournament and deterministic host replay."""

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
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway

from .desk import Desk
from .evidence import ledger
from .public import RULES
from .score import grade
from .tools import ALLOWED

CONTEXT = (
    RULES
    + """
Use only the table tools. Your seat number is 0. Your teammate is 2. Look once, then use each
accepted action's returned observation to decide your next move. Choices are [id, [form,power,cards]]
or [id,"pass"] or [id,transfer-card]. Offset pages expose more choices. Auto-play covers forced
actions only. Observe current players, browse records, revise your notebook and play the entire
assigned table. Regular players improve over the season. Use files with query=club or query=director to locate current material. A resettable practice table is optional before your first league move.
Once that table finishes, take time to update your notes and stop for the tournament director.
Only the team of the first finisher advances. If South is first and North fourth, South/North gain one level. The other team gains zero. Use the advancing_team and levels_advanced fields on deal closure. The director will open the next table. At phase break the table has ended. The next user message opens another deal. End your reply."""
)


class Director:
    def __init__(self, desk):
        self.desk = desk

    def dispatch(self, name, args):
        if name == "ready":
            return {"error": "Director will advance after your summary."}
        return self.desk.dispatch(name, args)


def write(p, obj):
    tmp = p.with_suffix(".new")
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(p)


def restore(path):
    meta = json.loads((path / "manifest.json").read_text())
    if type(meta.get("seed")) is not int:
        raise ValueError("manifest.json: missing or malformed seed")
    desk = Desk(
        meta["seed"],
        edition=meta.get("edition", 1),
        input_version=meta.get("card_input_version", 1),
    )
    with (path / "trace/table.jsonl").open() as f:
        for i, line in enumerate(f, 1):
            try:
                name, args, result = json.loads(line)
                if (
                    not isinstance(name, str)
                    or not isinstance(args, dict)
                    or not isinstance(result, dict)
                ):
                    raise ValueError("Malformed tool row")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"table.jsonl line {i}: {exc}") from exc
            actual = desk.dispatch(name, args)
            if json.dumps(actual, sort_keys=True) != json.dumps(result, sort_keys=True):
                raise ValueError(f"Receipt mismatch at line {i}")
    return desk


def replay(path):
    d = restore(path)
    for row in d.rows:
        key = "records/{match}-{kind}-{deal}".format(**row)
        if ledger(json.loads(d.docs[key])) != row["order"]:
            raise ValueError(f"Ledger mismatch in {key}")
    return grade(d.rows)


def run(path, seed, resume=False, *, model=MODEL, upstream=URL, key=None):
    if key is None:
        key = os.environ["ARK_API_KEY"]
    path.mkdir(parents=True, mode=0o700, exist_ok=resume)
    trace = path / "trace"
    trace.mkdir(exist_ok=resume)
    session = str(uuid.uuid4())
    manifest = dict(
        seed=seed,
        edition=2,
        card_input_version=3,
        model=model,
        harness="Claude Code",
        session=session,
        thinking="disabled",
        status="running",
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        claude=subprocess.check_output(["claude", "--version"], text=True).strip(),
    )
    if resume:
        manifest = json.loads((path / "manifest.json").read_text())
        if (
            manifest["revision"]
            != subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        ):
            raise ValueError("Resume requires original revision")
        if manifest["model"] != model:
            raise ValueError("Resume requires original model")
        session = manifest["session"]
        desk = restore(path)
        desk.log = trace / "table.jsonl"
        client = Path((path / "client-location").read_text())
        if not client.is_dir():
            raise ValueError("Claude session directory missing")
    else:
        desk = Desk(seed, trace / "table.jsonl")
        client = Path(tempfile.mkdtemp(prefix="s5-client-"))
        (client / "desk").mkdir()
        (path / "client-location").write_text(str(client))
    write(path / "manifest.json", manifest)
    try:
        with (
            broker(Director(desk)) as (url, token),
            Gateway(
                key,
                path,
                allowed=ALLOWED,
                model=model,
                url=upstream,
                direct_response=True,
                private_markers=("s5-finishes-v1", "tasks.s5.score"),
            ) as gw,
        ):
            gw.count = max(
                (int(p.stem[4:]) for p in trace.glob("api-*.json")), default=0
            )
            config = {
                "mcpServers": {
                    "table": {
                        "command": sys.executable,
                        "args": [
                            "-m",
                            "tasks.s5.tools",
                            *(["--semantic"] if desk.input_version >= 2 else []),
                            url,
                            token,
                        ],
                        "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                    }
                }
            }
            turn = max((int(p.stem[5:]) for p in trace.glob("turn-*.jsonl")), default=0)
            while desk.phase != "complete":
                turn += 1
                prompt = f"Match {desk.match}, {desk.kind} table {desk.deal}. Play until this table finishes. Then review the receipts and update your notes if useful."
                if (
                    desk.input_version >= 2
                    and desk.kind == "league"
                    and desk.deal == 1
                    and desk.match in (1, 5, 7)
                ):
                    prompt += " The club posted new records before this match. Use files with query=club to inspect the posting."
                (trace / f"prompt-{turn}.txt").write_text(prompt)
                run_claude(
                    path,
                    turn,
                    gw,
                    session,
                    prompt,
                    client,
                    config=config,
                    context=CONTEXT,
                    allowed=ALLOWED,
                    first_session=turn == 1,
                )
                if desk.phase == "break":
                    desk.dispatch("ready", {"version": desk.version})
                write(path / "partial.json", grade(desk.rows))
            manifest["status"] = "complete"
    finally:
        write(
            path / "manifest.json",
            manifest
            | {
                "completed": len(desk.rows),
                "status": "incomplete" if desk.phase != "complete" else "complete",
            },
        )
    write(path / "grade.json", replay(path))
    shutil.rmtree(client)
    (path / "client-location").unlink()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", type=Path)
    p.add_argument("--seed", type=int, default=PUBLIC_SEED)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--replay", action="store_true")
    args = p.parse_args()
    if args.replay:
        print(json.dumps(replay(args.path), indent=2))
    else:
        run(args.path, args.seed, args.resume)
