"""Prepare, operate or replay an isolated Meridian office."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import mkdtemp

from tasks.w1.claude import run_claude
from tasks.w1.gateway import LOCAL_QWEN, MODEL, URL, Gateway
from tasks.w1.office import IMAGE
from tasks.w1.review import events, summarize

from .flow import DAYS, advance, replay, save, seal, start
from .materials import PROMPTS
from .mounts import verify
from .office import TOOLS
from .transcript import PRIVATE_MARKERS, audit


def live(run, provider="deepseek"):
    local = provider == "qwen"
    model = LOCAL_QWEN if local else MODEL
    url = "http://127.0.0.1:19148/v1/chat/completions" if local else URL
    key = "local" if local else os.environ["ARK_API_KEY"]
    compact_window = 180000 if local else None
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    allowed = frozenset("mcp__office__" + t["name"] for t in TOOLS)
    session = str(uuid.uuid4())
    start(run)
    save(
        run / "environment.json",
        {
            "model": model,
            "provider": provider,
            "native_compact_window": compact_window,
            "reasoning": "disabled" if local else "provider-default",
            "image": image,
            "session": session,
            "claude": subprocess.check_output(
                ["claude", "--version"], text=True
            ).strip(),
        },
    )
    try:
        client = Path(mkdtemp(prefix="meridian-cc-"))
        with Gateway(
            key,
            run,
            model=model,
            url=url,
            direct_response=local,
            allowed=allowed,
            private_markers=PRIVATE_MARKERS,
            timeout=600,
        ) as gw:
            (client / "desk").mkdir()
            save(run / "client.json", {"directory": str(client), "session": session})
            for day in DAYS:
                advance(run, day)
                verify(run, day, image)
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
                    compact_window=compact_window,
                )
                init = [
                    event
                    for _, event in events(run / "trace" / f"turn-{day}.jsonl")
                    if event and event.get("subtype") == "init"
                ]
                if (
                    len(init) != 1
                    or set(init[0].get("tools", [])) != allowed
                    or [
                        (srv["name"], srv["status"])
                        for srv in init[0].get("mcp_servers", [])
                    ]
                    != [("office", "connected")]
                ):
                    raise RuntimeError(
                        f"Unexpected participant tool surface in shift {day}"
                    )
                verify(run, day, image, delivery=True)
                seal(run, day, calls)
    except BaseException:
        meta = json.loads((run / "manifest.json").read_text())
        meta["status"] = "interrupted"
        save(run / "manifest.json", meta)
        raise
    else:
        (journal,) = (client / "config/projects").glob(f"*/{session}.jsonl")
        shutil.copyfile(journal, run / "trace/claude-session.jsonl")
        shutil.rmtree(client)
        (run / "client.json").unlink()
    finally:
        save(run / "usage.json", summarize(run))
        save(run / "audit.json", audit(run))
    from .grade import grade

    save(run / "grade.json", grade(run))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=(
            "preview",
            "live",
            "replay",
            "calibrate",
            "grade",
            "audit",
            "inventory",
            "scope",
        ),
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--scope-csv", type=Path, help="Output file for the host document-use register"
    )
    parser.add_argument("--through", type=int, choices=DAYS, default=1)
    parser.add_argument(
        "--anchors",
        type=Path,
        help="Frozen development profit-anchors.json for this edition",
    )
    parser.add_argument(
        "--provider",
        choices=("deepseek", "qwen"),
        default="deepseek",
        help="Claude Code live upstream",
    )
    opt = parser.parse_args()
    run = opt.directory.resolve()
    if opt.action == "live":
        live(run, opt.provider)
    elif opt.action == "scope":
        from .scope import audit as scope_audit

        if not opt.scope_csv:
            parser.error("scope requires --scope-csv")
        print(json.dumps(scope_audit(run, opt.scope_csv), indent=2))
    elif opt.action == "inventory":
        from .catalogue import inspect

        print(json.dumps(inspect(run), indent=2))
    elif opt.action == "calibrate":
        from .calibration import calibrate

        result = calibrate(run)
        print(json.dumps(result, indent=2))
        if not result["within_contract"]:
            raise SystemExit(1)
    elif opt.action == "audit":
        print(json.dumps(audit(run), indent=2))
    elif opt.action == "grade":
        from .grade import PROFIT_ANCHORS, grade

        if opt.anchors and json.loads(opt.anchors.read_text()) != list(PROFIT_ANCHORS):
            parser.error("Supplied profit anchors differ from this scoring edition")
        result = grade(run)
        save(run / "grade.json", result)
        print(result["score"])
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
