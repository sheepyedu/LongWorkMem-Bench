"""A full Crossport session through native Claude Code and a private Chat Completions gateway."""

import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid

from tasks.c1.runstate import freeze
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, LOCAL_QWEN, MODEL, URL
from ..audit import MARKERS
from ..grade import fingerprint, grade
from ..run import ALLOWED, CONTEXT
from ..v5 import replay
from . import scenario as blind
from . import interruption


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def native_client(dest, session, prior=None):
    with TemporaryDirectory(prefix="crossport-cc-") as folder:
        client = Path(folder)
        (client / "desk").mkdir()
        if prior:
            previous = prior / "native" / f"{session}.jsonl"
            project = re.sub(r"[^a-zA-Z0-9]", "-", str(client / "desk"))
            resumed = client / "config/projects" / project
            resumed.mkdir(parents=True)
            shutil.copy2(previous, resumed / previous.name)
            results = prior / "native/tool-results"
            if results.exists():
                shutil.copytree(
                    results, resumed / session / "tool-results", symlinks=True
                )
        try:
            yield client
        finally:
            for file in (client / "config/projects").glob(f"*/{session}.jsonl"):
                if file.is_file() and not file.is_symlink():
                    archive = dest / "native"
                    archive.mkdir(exist_ok=True)
                    shutil.copy2(file, archive / file.name)
                    results = file.with_suffix("") / "tool-results"
                    if results.is_dir():
                        shutil.copytree(
                            results, archive / "tool-results", symlinks=True
                        )


@contextmanager
def resumed_trace(trace, turn, before=None):
    # Preserve the complete pre-interruption prefix along with the resumed invocation.
    before = before or trace.parent / "interruption"
    before.mkdir(parents=True)
    names = [f"turn-{turn}.jsonl", f"turn-{turn}.stderr"]
    for name in names:
        (trace / name).rename(before / name)
    try:
        yield
    finally:
        for name in names:
            with (before / (name + ".joined")).open("xb") as joined:
                for part in (before / name, trace / name):
                    if part.exists():
                        with part.open("rb") as source:
                            shutil.copyfileobj(source, joined)
            (before / (name + ".joined")).replace(trace / name)


def run(dest, provider, prior=None, compact_window=None, *, desk=blind, host_interruption=False):
    scoring = getattr(desk, "SCORING", "5.0")
    model = {"deepseek": MODEL, "qwen": LOCAL_QWEN}[provider]
    if model == LOCAL_QWEN:
        url, key = "http://127.0.0.1:19148/v1/chat/completions", "local"
    else:
        url, key = URL, os.environ["ARK_API_KEY"]
    image = subprocess.check_output(
        ["docker", "image", "inspect", desk.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    parent = None
    interrupted = None
    previous_calls = 0
    pending_calls = 0
    resume_turn = 1
    if host_interruption and prior is None:
        raise ValueError("An original stopped run is required")
    if prior:
        parent = json.loads((prior / "manifest.json").read_bytes())
        if (
            parent["protocol"] != desk.VERSION
            or parent["status"] != "error"
            or parent["model"] != model
        ):
            raise ValueError("The stopped session must use the same model and material")
        if host_interruption:
            interrupted = interruption.verify(prior, parent, desk, image, compact_window)
            previous_calls = interrupted["previous_calls"]
            pending_calls = interrupted["partial_release_calls"]
            resume_turn = interrupted["partial_release"]
        else:
            if parent["turns"]:
                raise ValueError("Context-limit continuation requires an interrupted opening shift")
            calls = sorted((prior / "trace").glob("api-*.json"))
            last = json.loads(calls[-1].read_bytes())
            if (
                last["turn"] != 1
                or last["status"] != 400
                or "maximum context length" not in last.get("error", "")
            ):
                raise ValueError("A recorded upstream context rejection is required")
            previous_calls = len(calls)
            if (
                parent["image"] != image
                or previous_calls != last["n"]
                or not compact_window
            ):
                raise ValueError(
                    "Changed image, missing calls or absent native compaction window"
                )
            pending_calls = previous_calls
    dest.mkdir(parents=True, mode=0o700, exist_ok=False)
    work = dest / "work"
    evidence = dest / "receipts"
    trace = dest / "trace"
    evidence.mkdir()
    trace.mkdir()
    if prior:
        shutil.copytree(prior / "work", work, symlinks=True)
        shutil.copytree(prior / "trace", trace, dirs_exist_ok=True)
        if interrupted:
            for name in ("receipts", "snapshots", "handover-5", "interruption"):
                source = prior / name
                if source.is_dir():
                    shutil.copytree(source, dest / name, dirs_exist_ok=True, symlinks=True)
    else:
        desk.setup(work)
    site = work / "project"
    materials = json.loads((desk.HERE / "materials.json").read_text())
    if (parent["initial_site"] if parent else fingerprint(site)) != materials[
        "initial_site"
    ]:
        raise ValueError("Issued site differs from the blind edition")
    forbidden = [s.encode() for s in (*MARKERS, *desk.PRIVATE_PHRASES)]
    for path in site.rglob("*"):
        if path.is_file():
            content = path.read_bytes()
            if any(s in content for s in forbidden):
                raise ValueError(
                    f"Private material in issued site at {path.relative_to(site)}"
                )
    session = parent["session"] if parent else str(uuid.uuid4())
    meta = dict(
        protocol=desk.VERSION,
        scoring=scoring,
        seed=desk.SEED,
        image=image,
        model=model,
        harness="claude-code",
        session=session,
        condition="continuous",
        effort="direct",
        limit=None,
        billed_cost=None,
        status="running",
        start=parent["start"] if parent else now(),
        budget_status="open",
        turns=list(parent["turns"]) if interrupted else [],
        initial_site=materials["initial_site"],
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=desk.HERE, text=True
        ).strip(),
        **desk.edition_hashes(),
    )
    if compact_window:
        meta["native_compact_window"] = compact_window
    if interrupted:
        if parent.get("continuation"):
            meta["prior_continuations"] = [*parent.get("prior_continuations", []), parent["continuation"]]
        meta["continuation"] = dict(
            time=now(), parent_git=parent["git"], same_session=True,
            trigger=interruption.HOST_STOP, **interrupted,
        )
    elif prior:
        meta["continuation"] = dict(
            time=now(),
            parent_git=parent["git"],
            same_session=True,
            previous_calls=previous_calls,
            previous_native=hashlib.sha256(
                (prior / "native" / f"{session}.jsonl").read_bytes()
            ).hexdigest(),
            workspace_at_interruption=fingerprint(work),
            original_end=parent["end"],
            trigger="upstream context limit",
            first_resumed_release_output_allowance=16384,
        )
    desk.write(dest / "manifest.json", meta)
    try:
        with (
            native_client(dest, session, prior) as client,
            Gateway(
                key,
                dest,
                model=model,
                url=url,
                allowed=ALLOWED,
                timeout=600,
                direct_response=True,
                bypass_proxy=True,
                private_markers=(*MARKERS, *desk.PRIVATE_PHRASES),
                inspect_body=getattr(desk, "verify_public", None),
            ) as gateway,
        ):
            gateway.count = previous_calls
            for turn in range(len(meta["turns"]) + 1, 10):
                states = replay.prior(dest, turn)
                advice = (
                    json.loads((evidence / f"advice-{turn - 1}.json").read_text())
                    if turn > 1
                    else None
                )
                recovering = bool(prior and turn == resume_turn)
                day = work / "tickets" / f"day-{turn:02}"
                packet = desk.packet(turn, states["east"])
                if recovering:
                    with TemporaryDirectory() as temp:
                        fresh = Path(temp)
                        (fresh / "tickets").mkdir()
                        prompt = desk.release(fresh, turn, packet, advice)
                        if (
                            fingerprint(fresh / "tickets" / day.name)
                            != fingerprint(day)
                            or prompt != (trace / f"prompt-{turn}.txt").read_text()
                        ):
                            raise ValueError(
                                "Original issued ticket changed before continuation"
                            )
                else:
                    prompt = desk.release(work, turn, packet, advice)
                    (trace / f"prompt-{turn}.txt").write_text(prompt)
                issued = fingerprint(day)
                env = {
                    "PYTHONPATH": str(desk.HERE.parents[2]),
                    "DOCKER_HOST": os.getenv(
                        "DOCKER_HOST", "unix:///var/run/docker.sock"
                    ),
                }
                if os.getenv("LWM_DOCKER_CLI"):
                    env["LWM_DOCKER_CLI"] = os.environ["LWM_DOCKER_CLI"]
                config = {
                    "mcpServers": {
                        "arcade": {
                            "command": sys.executable,
                            "args": [
                                "-m",
                                "tasks.c4.run",
                                "--serve",
                                str(dest),
                                str(turn),
                                image,
                            ],
                            "env": env,
                        }
                    }
                }
                invocation = prompt
                if recovering and interrupted:
                    invocation = "Continue the interrupted work on this release from the existing desk."
                    (trace / f"continuation-{turn}.txt").write_text(invocation)
                before = interruption.evidence_dir(dest, interrupted) if recovering and interrupted else None
                with resumed_trace(trace, turn, before) if recovering else nullcontext():
                    calls = run_claude(
                        dest,
                        turn,
                        gateway,
                        session,
                        invocation,
                        client,
                        config=config,
                        context=CONTEXT,
                        allowed=ALLOWED,
                        first_session=turn == 1 and not recovering,
                        compact_window=compact_window,
                        max_output_tokens=16384 if recovering and not interrupted else None,
                    )
                if recovering:
                    calls += pending_calls
                tree = dest / "snapshots" / str(turn)
                omitted = freeze(site, tree)
                record = desk.checkpoint(dest, turn, image, states, evidence)
                row = dict(
                    turn=turn,
                    requests=calls,
                    source=fingerprint(tree),
                    omitted=omitted,
                    issued=issued,
                    receipt=replay.receipt_hash(record),
                    prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                )
                if turn == 5:
                    freeze(work, dest / "handover-5")
                    row["workspace"] = fingerprint(dest / "handover-5")
                meta["turns"].append(row)
                desk.write(dest / "manifest.json", meta)
                print(
                    f"Frozen release {turn}/9 ({calls} provider requests)", flush=True
                )
        meta.update(status="complete", budget_status="completed without request cap")
    except BaseException:
        meta.update(status="error", budget_status="interrupted")
        raise
    finally:
        meta["end"] = now()
        desk.write(dest / "manifest.json", meta)
    return grade(dest, dest / "evaluation", scoring)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--model", choices=("deepseek", "qwen"), required=True)
    parser.add_argument("--compact-window", type=int)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--host-interruption", action="store_true")
    parser.add_argument("--edition", choices=("5.2", "5.3", "5.4", "5.4.1", "5.5"), default="5.2")
    args = parser.parse_args()
    from ..v53 import scenario as commissioning
    from ..v54 import scenario as ordinary
    from ..v541 import scenario as handoff_desk
    from ..v55 import scenario as archive_desk
    edition = {"5.2": blind, "5.3": commissioning, "5.4": ordinary, "5.4.1": handoff_desk, "5.5": archive_desk}[args.edition]
    run(args.dest.resolve(), args.model, args.resume_from, args.compact_window,
        desk=edition, host_interruption=args.host_interruption)
