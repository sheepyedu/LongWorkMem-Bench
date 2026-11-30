"""Play the Century edition in one isolated native Codex thread."""

import argparse
from datetime import UTC, datetime
import os
from pathlib import Path
import subprocess

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from tasks.protocol import PUBLIC_SEED
from tasks.s5.run import write

from .desk import Desk
from .input_contract import CURRENT_INPUT, guidance, rules
from .run import window_prompt
from .score import CENTURY_VERSION, grade, restore
from .tools import FESTIVAL_TOOLS


SEAT_INSTRUCTIONS = (
    "Use the seven club tools to interact with the table and your notebook."
)


def run(dest, model, effort):
    url = os.environ["OPENAI_BASE_URL"]
    if not os.environ.get("OPENAI_API_KEY"):
        raise ValueError(
            "Set the host OPENAI_API_KEY for the chosen Responses endpoint"
        )
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    (trace / "table.jsonl").touch()
    desk = Desk(PUBLIC_SEED, dest, input_version=CURRENT_INPUT)
    meta = dict(
        seed=PUBLIC_SEED,
        model=model,
        effort=effort,
        provider=url,
        edition=CENTURY_VERSION,
        input_version=CURRENT_INPUT,
        harness="codex-app-server",
        turns=[],
        status="running",
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
        started_at=datetime.now(UTC).isoformat(),
    )
    write(dest / "manifest.json", meta)
    try:
        with Client(dest, model, effort, provider_url=url) as client:
            meta["session"] = client.start(
                rules(CURRENT_INPUT) + guidance(CURRENT_INPUT),
                FESTIVAL_TOOLS,
                language="en",
                seat_instructions=SEAT_INSTRUCTIONS,
            )
            idx = 0
            while True:
                stage = desk.game.round
                prompt = window_prompt(desk)
                entry = dict(window=stage, attempts=[])
                meta["turns"].append(entry)
                while not desk.game.closed or desk.reflection_due:
                    idx += 1
                    entry["attempts"].append(idx)
                    write(dest / "manifest.json", meta)
                    (trace / f"prompt-{idx}.txt").write_text(prompt)
                    answer, _ = client.turn(idx, prompt, desk.dispatch)
                    if (
                        recorded_turn(dest, idx, client.thread, prompt, client.specs)
                        != answer
                    ):
                        raise ValueError(f"Native transcript mismatch in turn {idx}")
                write(dest / "partial.json", grade(desk))
                print(f"window {stage} closed", flush=True)
                if stage == desk.game.length:
                    break
                desk.next_round()
        result = grade(restore(dest))
        if not result["complete"]:
            raise ValueError("Incomplete season")
        write(dest / "grade.json", result)
        write(dest / "usage.json", native_usage(dest, meta))
        meta["status"] = "complete"
    finally:
        if meta["status"] != "complete":
            meta["status"] = "interrupted"
        meta["ended_at"] = datetime.now(UTC).isoformat()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--effort", default="low", choices=("low", "medium", "high"))
    args = parser.parse_args()
    run(args.path.resolve(), args.model, args.effort)
