"""Run and replay S4's early board using one native Codex thread."""

import subprocess
from datetime import UTC, datetime

from tasks.codex_client import Client

from .records import write
from .runtime import environment, play_phases
from .schedule import CONTEXT, PROTOCOL
from .tools import TOOLS


def run_codex_game(dest, image, model, effort):
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    (trace / "mcp.jsonl").touch()
    meta = {
        "model": model,
        "effort": effort,
        "harness": "codex-app-server",
        "protocol": PROTOCOL,
        "arm": "single",
        "case": "site21",
        "opponent": "strategic",
        "blocks": [],
        "status": "running",
        "start": datetime.now(UTC).isoformat(),
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "codex": subprocess.check_output(["codex", "--version"], text=True).strip(),
        "image": subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", image], text=True
        ).strip(),
    }
    write(dest / "manifest.json", meta)
    try:
        with (
            environment(
                meta["image"],
                trace,
                dest / "memory.json",
            ) as desk,
            Client(dest, model, effort) as client,
        ):
            session = client.start(CONTEXT, TOOLS, language="en")
            play_phases(desk, dest, meta, session, client.turn)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="failed", error=str(exc))
        raise
    finally:
        meta["end"] = datetime.now(UTC).isoformat()
        write(dest / "manifest.json", meta)
