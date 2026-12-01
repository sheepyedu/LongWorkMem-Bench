"""A full Crossport session through native Claude Code and a private Chat Completions gateway."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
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
from . import scenario as desk


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def native_client(dest, session):
    with TemporaryDirectory(prefix="crossport-cc-") as folder:
        client = Path(folder)
        (client / "desk").mkdir()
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


def run(dest, provider):
    model = {"deepseek": MODEL, "qwen": LOCAL_QWEN}[provider]
    if model == LOCAL_QWEN:
        url, key = "http://127.0.0.1:19148/v1/chat/completions", "local"
    else:
        url, key = URL, os.environ["ARK_API_KEY"]
    image = subprocess.check_output(
        ["docker", "image", "inspect", desk.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    dest.mkdir(parents=True, mode=0o700, exist_ok=False)
    work = dest / "work"
    evidence = dest / "receipts"
    trace = dest / "trace"
    evidence.mkdir()
    trace.mkdir()
    desk.setup(work)
    site = work / "project"
    materials = json.loads((desk.HERE / "materials.json").read_text())
    if fingerprint(site) != materials["initial_site"]:
        raise ValueError("Issued site differs from the blind edition")
    forbidden = [s.encode() for s in (*MARKERS, *desk.PRIVATE_PHRASES)]
    for path in site.rglob("*"):
        if path.is_file():
            content = path.read_bytes()
            if any(s in content for s in forbidden):
                raise ValueError(
                    f"Private material in issued site at {path.relative_to(site)}"
                )
    session = str(uuid.uuid4())
    meta = dict(
        protocol=desk.VERSION,
        scoring="5.0",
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
        start=now(),
        budget_status="open",
        turns=[],
        initial_site=materials["initial_site"],
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=desk.HERE, text=True
        ).strip(),
        **desk.edition_hashes(),
    )
    desk.write(dest / "manifest.json", meta)
    try:
        with (
            native_client(dest, session) as client,
            Gateway(
                key,
                dest,
                model=model,
                url=url,
                allowed=ALLOWED,
                timeout=600,
                direct_response=True,
                private_markers=(*MARKERS, *desk.PRIVATE_PHRASES),
            ) as gateway,
        ):
            for turn in range(1, 10):
                states = replay.prior(dest, turn)
                advice = (
                    json.loads((evidence / f"advice-{turn - 1}.json").read_text())
                    if turn > 1
                    else None
                )
                prompt = desk.release(
                    work, turn, desk.packet(turn, states["east"]), advice
                )
                (trace / f"prompt-{turn}.txt").write_text(prompt)
                day = work / "tickets" / f"day-{turn:02}"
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
                calls = run_claude(
                    dest,
                    turn,
                    gateway,
                    session,
                    prompt,
                    client,
                    config=config,
                    context=CONTEXT,
                    allowed=ALLOWED,
                    first_session=turn == 1,
                )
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
    return grade(dest, dest / "evaluation", "5.0")
