"""One native Claude Code campaign using the isolated OrbitCraft shell."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
import uuid
from threading import Lock
from urllib.parse import urlsplit

from tasks.c4.v52.claude import native_client
from tasks.s4.tools import broker
from tasks.s10.claude import CommandTransport, frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, QWEN_DIRECT_MODELS, URL
from .run import BRIEF, EDITION, TOOL, attendance_prompt
from .host.admission import verify_admission
from .host.desk import Desk, PRIVATE, store
from .host.judge import Judge

NAME = "mcp__table__orbit_shell"


def inspect_wire(body):
    catalog = json.loads(body).get("tools", [])
    if catalog and [
        (x["function"]["name"], x["function"]["parameters"]) for x in catalog
    ] != [(NAME, TOOL["inputSchema"])]:
        raise ValueError("Unexpected participant tool catalogue")


class Shell:
    def __init__(self, desk):
        self.desk = desk
        self.lock = Lock()
        self.deadline = None

    def dispatch(self, name, args):
        if name != TOOL["name"] or set(args) != {"command"}:
            raise ValueError("Unknown desk operation")
        with self.lock:
            remaining = (
                self.deadline - time.monotonic() if self.deadline is not None else None
            )
            return self.desk.shell(
                args["command"], save_long_output=True, remaining_seconds=remaining
            )


def attendance(desk, shell, run, gw, meta, client, cfg, i, seconds=None):
    prompt = attendance_prompt(desk, i, seconds)
    start = time.monotonic()
    shell.deadline = start + seconds if seconds is not None else None
    count = gw.count
    termination = "returned"
    try:
        run_claude(
            run,
            i,
            gw,
            meta["session"],
            prompt,
            client,
            config=cfg,
            context=BRIEF,
            allowed=[NAME],
            first_session=i == 1,
            compact_window=meta.get("compact_window", 100000),
            compact_percent=meta.get("compact_percent", 65),
            max_output_tokens=8192,
            timeout_seconds=seconds,
        )
    except subprocess.TimeoutExpired:
        if seconds is None:
            raise
        termination = "operator_time_budget"
    elapsed = time.monotonic() - start
    with shell.lock:
        sealed = desk.seal(uuid.uuid4().hex, implicit=True)
    meta["turns"].append(
        dict(
            attendance=i,
            requests=gw.count - count,
            seal=sealed,
            termination=termination,
            working_seconds=elapsed,
            budget_seconds=seconds,
        )
    )
    store(run / "run.json", meta)
    if desk.error:
        raise RuntimeError(desk.error)


def run(root, run, provider, seconds=None, *, upstream_url=None, model=None):
    if (upstream_url is None) != (model is None):
        raise ValueError("--upstream-url and --model must be provided together")
    configured = upstream_url is not None
    if configured and (not upstream_url.strip() or not model.strip()):
        raise ValueError("Upstream URL and model must be non-empty")
    if configured:
        parsed = urlsplit(upstream_url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment):
            raise ValueError("Expected an HTTP(S) upstream URL without credentials, query or fragment")
    selected_model = model if configured else MODEL
    selected_url = upstream_url if configured else URL
    direct_response = selected_model == MODEL or selected_model in QWEN_DIRECT_MODELS
    compact_window, compact_percent = (272000, 90) if configured else (100000, 65)
    if seconds is not None and seconds <= 0:
        raise ValueError("Attendance budget must be positive")
    key = "remote" if provider else os.environ["C11_API_KEY" if configured else "ARK_API_KEY"]

    def check_reply(reply):
        if reply.get("model") != selected_model:
            raise ValueError("Unexpected provider model identity")

    receipt = verify_admission(
        root / "acceptance/admission.json",
        root / "deck-locked",
        root / "vault",
        root / "verify",
    )
    session = str(uuid.uuid4())
    with (
        Desk(run, root / "deck-locked", root / "vault", root / "verify") as desk,
        native_client(run, session) as client,
    ):
        meta = dict(
            model=selected_model,
            edition=EDITION,
            harness="Claude Code",
            client_version=subprocess.check_output(
                ["claude", "--version"], text=True
            ).strip(),
            compact_window=compact_window,
            compact_percent=compact_percent,
            max_output_tokens=8192,
            session=session,
            attendance_budget_seconds=seconds,
            admission=receipt,
            turns=[],
            thinking="disabled" if direct_response else "provider_default",
            status="running",
        )
        store(run / "run.json", meta)
        shell = Shell(desk)
        with (
            broker(shell, max_body_bytes=2_400_256) as (url, token),
            Gateway(
                key,
                run,
                allowed=[NAME],
                private_markers=PRIVATE,
                url=selected_url,
                model=selected_model,
                direct_response=direct_response,
                inspect_body=inspect_wire,
                inspect_reply=check_reply,
                timeout=240,
            ) as gw,
        ):
            if provider:
                gw.opener = CommandTransport(provider)
            cfg = frozen_mcp(
                client, url, token, [TOOL], recover_errors=True, timeout=1810
            )
            for i in range(1, 6):
                attendance(desk, shell, run, gw, meta, client, cfg, i, seconds)
        meta["status"] = "sealed"
        store(run / "run.json", meta)
    return Judge(run, root / "vault", root / "verify", run / "evaluation").grade()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "--attendance-seconds",
        type=int,
        help="Optional wall-clock budget for this experiment",
    )
    p.add_argument("--upstream-url", help="OpenAI-compatible chat completions URL")
    p.add_argument("--model", help="Exact upstream model ID")
    p.add_argument("--provider-command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    print(
        json.dumps(
            run(
                args.root.resolve(),
                args.dest.resolve(),
                args.provider_command,
                args.attendance_seconds,
                upstream_url=args.upstream_url,
                model=args.model,
            )
        )
    )
