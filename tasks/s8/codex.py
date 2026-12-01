"""Run and replay the fixed S8 voyage using one native Codex thread."""

import subprocess
from datetime import UTC, datetime

from tasks.codex_client import Client
from tasks.s4.records import write

from .interface import TOOLS
from .orders import BRIEFING_EDITION, FIELD_MANUAL, PROTOCOL, TOTAL
from .relief import notice, restore_prefix, shift_starts
from .run import IMAGE, engine, order
from .world import fingerprint


def run_codex_game(
    dest,
    model="gpt-6.1-terra",
    effort="medium",
    *,
    compact_at=None,
    relief_prefix=None,
    dispatch_prefix=None,
):
    if relief_prefix and dispatch_prefix:
        raise ValueError("Choose one handover condition")
    source = dispatch_prefix or relief_prefix
    mode = "continuous"
    if source:
        mode = "dispatch-handover" if dispatch_prefix else "relief-after-32"
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    (trace / "mcp.jsonl").touch()
    meta = {
        "model": model,
        "effort": effort,
        "crew_condition": mode,
        "native_compact_at": compact_at,
        "harness": "codex-app-server",
        "protocol": PROTOCOL,
        "briefing": BRIEFING_EDITION,
        "blocks": [],
        "status": "running",
        "start": datetime.now(UTC).isoformat(),
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "codex": subprocess.check_output(["codex", "--version"], text=True).strip(),
        "image": subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
        ).strip(),
    }
    write(dest / "manifest.json", meta)
    try:
        with (
            engine(trace, meta["image"]) as desk,
            Client(
                dest,
                model,
                effort,
                compact_at=compact_at,
                allow_empty_resource_listing=True,
            ) as client,
        ):
            starts = shift_starts(meta)
            first = starts[1] if source else 1
            if source:
                restore_prefix(source, dest, meta, desk, order, watches=first - 1)
                write(dest / "manifest.json", meta)
            for idx in range(first, TOTAL + 1):
                fresh = idx in starts
                if fresh:
                    session = client.start(FIELD_MANUAL, TOOLS, language="en")
                panel = desk.start(idx)
                task = order(idx, panel) + notice(
                    idx, bool(source), dispatch_only=bool(dispatch_prefix)
                )
                (trace / f"prompt-{idx}.txt").write_text(task)
                block = {
                    "index": idx,
                    "phase": str(idx),
                    "table": "harbour",
                    "session": session,
                    "first_session": fresh,
                    "panel_hash": fingerprint(panel),
                    "first_tool": desk.seq + 1,
                }
                meta["blocks"].append(block)
                write(dest / "manifest.json", meta)
                client.turn(idx, task, desk.dispatch)
                block.update(last_tool=desk.seq)
                write(dest / "manifest.json", meta)
                print(f"watch {idx}: {desk.seq} tools", flush=True)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="failed", error=str(exc))
        raise
    finally:
        meta["end"] = datetime.now(UTC).isoformat()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "--compact-at",
        type=int,
        default=None,
        help="Optional research condition: native Codex compaction threshold in tokens.",
    )
    prefix = p.add_mutually_exclusive_group()
    prefix.add_argument(
        "--dispatch-prefix",
        type=Path,
        help="Replay 64 identical watches and hand dispatch to one new native crew.",
    )
    prefix.add_argument(
        "--relief-prefix",
        type=Path,
        help="Replay a matched 32-watch prefix, then start a new crew every eight watches. All player notes persist.",
    )
    args = p.parse_args()
    run_codex_game(
        args.dest,
        compact_at=args.compact_at,
        relief_prefix=args.relief_prefix,
        dispatch_prefix=args.dispatch_prefix,
    )
