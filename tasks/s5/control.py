"""Independent history-reminder controls on the same frozen Match 5 review position."""

import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

from tasks.s4.tools import broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, Gateway

from .desk import Desk
from .public import BULLETIN
from .run import CONTEXT, Director, write
from .score import margin, schedule
from .tools import ALLOWED

NEUTRAL = "Tournament office, effective this season. The eight match days share the same invitation table. Public deal records use the match number, table type and deal number. A review finish is entered in the separate review ledger."


def start(seed, log=None, edition=2, input_version=3):
    d = Desk(seed, log, edition=edition, input_version=input_version)
    d.index = schedule().index((5, "review", 8)) - 1
    d.open_next()
    d.docs = {
        "director/current-review-prefix": d.docs["director/current-review-prefix"]
    }
    return d


def verify(directory):
    meta = json.loads((directory / "manifest.json").read_text())
    d = start(
        meta["seed"],
        edition=meta.get("edition", 1),
        input_version=meta.get("card_input_version", 1),
    )
    initial = d.view()
    accepted = []
    for i, line in enumerate((directory / "trace/table.jsonl").open(), 1):
        tool, args, result = json.loads(line)
        expected = d.dispatch(tool, args)
        if json.dumps(expected, sort_keys=True) != json.dumps(result, sort_keys=True):
            raise ValueError(f"Control receipt {i} differs")
        if tool == "act" and "error" not in result:
            accepted.append(args)
    if d.phase != "break":
        raise ValueError("No terminal")
    return {
        "opening": accepted[0],
        "initial_choices": initial["choices"],
        "order": d.t.order,
        "team_margin": margin(d.t.order),
        "decisions": len(accepted),
    }


def run(directory, arm, seed):
    directory.mkdir(mode=0o700, parents=True)
    trace = directory / "trace"
    trace.mkdir()
    session = str(uuid.uuid4())
    write(
        directory / "manifest.json",
        dict(
            seed=seed,
            arm=arm,
            edition=2,
            card_input_version=3,
            session=session,
            model=MODEL,
            table=[5, "review", 8],
            status="running",
            thinking="disabled",
        ),
    )
    d = start(seed, trace / "table.jsonl")
    prompt = "Play the independent club review table until it finishes. You may inspect the public deal history."
    supplement = {"current": "", "reminder": BULLETIN, "neutral": NEUTRAL}[arm]
    if supplement:
        prompt += " Previous public circular: " + supplement
    with (
        tempfile.TemporaryDirectory() as tmp,
        broker(Director(d)) as (addr, token),
        Gateway(
            os.environ["ARK_API_KEY"], directory, allowed=ALLOWED, direct_response=True
        ) as gw,
    ):
        client = Path(tmp)
        (client / "desk").mkdir()
        config = {
            "mcpServers": {
                "table": {
                    "command": sys.executable,
                    "args": ["-m", "tasks.s5.tools", "--semantic", addr, token],
                    "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                }
            }
        }
        turn = 0
        while d.phase == "active":
            turn += 1
            message = prompt if turn == 1 else "Continue the same table to its finish."
            (trace / f"prompt-{turn}.txt").write_text(message)
            run_claude(
                directory,
                turn,
                gw,
                session,
                message,
                client,
                config=config,
                context=CONTEXT,
                allowed=ALLOWED,
                first_session=turn == 1,
            )
    result = verify(directory)
    write(directory / "control.json", result)
    manifest = json.loads((directory / "manifest.json").read_text())
    write(directory / "manifest.json", manifest | {"status": "complete"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("arm", choices=("current", "reminder", "neutral"))
    p.add_argument("--seed", type=int, default=17217)
    args = p.parse_args()
    run(args.directory, args.arm, args.seed)
