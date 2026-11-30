"""Prepare, operate or replay an isolated Meridian office."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway
from tasks.w1.office import IMAGE, shell
from tasks.w1.review import summarize

from .flow import DAYS, advance, replay, save, seal, start
from .materials import PROMPTS
from .office import TOOLS
from .transcript import audit


def live(run):
    key = os.environ["ARK_API_KEY"]
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    allowed = frozenset("mcp__office__" + t["name"] for t in TOOLS)
    session = str(uuid.uuid4())
    start(run)
    save(
        run / "environment.json",
        {
            "model": MODEL,
            "image": image,
            "session": session,
            "claude": subprocess.check_output(
                ["claude", "--version"], text=True
            ).strip(),
        },
    )
    try:
        with (
            TemporaryDirectory() as tmp,
            Gateway(
                key,
                run,
                model=MODEL,
                url=URL,
                allowed=allowed,
                private_markers=("tasks.w7.grade", "w7-score/", "tasks/w7/controls.py"),
                timeout=600,
            ) as gw,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()
            for day in DAYS:
                advance(run, day)
                test = f"test -r inbox/{day:02}/Work-order.md && test -w out && test ! -e ../desk.db"
                if day > 2:
                    test += " && test ! -r input/loan/'Helios framework.md'"
                if shell(run / "work", test, "docker", image=image, check_runtime=True)[
                    "status"
                ]:
                    raise RuntimeError("Office mount verification failed")
                cfg = {
                    "mcpServers": {
                        "office": {
                            "command": sys.executable,
                            "args": ["-m", "tasks.w7.office", str(run), str(day)],
                            "env": {
                                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                                "W1_OFFICE_IMAGE_ID": image,
                                "DOCKER_HOST": os.environ["DOCKER_HOST"],
                            },
                        }
                    }
                }
                prompt = f"Shift {day}. " + PROMPTS[day - 1]
                (run / "trace" / f"prompt-{day}.txt").write_text(prompt)
                calls = run_claude(
                    run,
                    day,
                    gw,
                    session,
                    prompt,
                    client,
                    config=cfg,
                    allowed=allowed,
                    context="Operate Meridian Plant A. Read input/Operating charter.md. Use the office tools and carry actual receipts forward.",
                    first_session=day == 1,
                )
                seal(run, day, calls)
    finally:
        save(run / "usage.json", summarize(run))
        save(run / "audit.json", audit(run))
    replay(run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "live", "replay"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--through", type=int, choices=DAYS, default=1)
    opt = parser.parse_args()
    run = opt.directory.resolve()
    if opt.action == "live":
        live(run)
    elif opt.action == "replay":
        print(json.dumps(replay(run), indent=2))
    else:
        start(run)
        for day in range(1, opt.through + 1):
            advance(run, day)
            if day < opt.through:
                seal(run, day)


if __name__ == "__main__":
    main()
