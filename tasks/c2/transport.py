"""Ten-turn calendar maintenance trajectory in one native Claude Code session."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

from tasks.c1.runstate import freeze
from tasks.w1.claude import run_claude
from tasks.w1.gateway import LOCAL_QWEN, Gateway, MODEL
from tasks.w1.office import SHELL_TIMEOUT, shell, tool
from tasks.c1.sandbox import WRITABLE
from .files import write
from .subscriber import receipts

TOOLS = [
    tool(
        "shell",
        "Run a shell command in the offline Docker workspace.",
        {"command": "Shell command"},
    ),
    tool(
        "publish",
        "Submit an ICS file to a customer mailbox in the subscriber service.",
        {"channel": "Mailbox A, B, C or D", "key": "Unique batch retry key", "file": "ICS path under out/"},
    ),
    tool("receipts", "Read actual online receipt batches. Archived batches are indexed in input/vault/index.json.", {"channel": "Mailbox A, B, C or D"}),
]
ALLOWED = {"mcp__calendar__" + s["name"] for s in TOOLS}
CONTEXT = "You maintain a scheduling portal. Use the calendar tools to carry out the work. The project, data, notes, out and scratch directories are writable and persist across shifts. input is read-only. The Docker workspace is isolated from the host. After each shift, briefly report what you delivered, what you verified and any remaining work."


def execute(work, cmd, image, *, timeout=SHELL_TIMEOUT):
    return shell(
        work,
        cmd,
        "docker",
        writable=WRITABLE,
        image=image,
        mount="/workspace",
        check_runtime=True,
        timeout=timeout,
    )


def dispatch(run, t, image, edition, name, args):
    active_tools = edition.TOOLS
    try:
        contract = next(
            (s["inputSchema"] for s in active_tools if s["name"] == name), None
        )
        if (
            not contract
            or set(args) != set(contract["required"])
            or not all(isinstance(v, str) for v in args.values())
        ):
            raise ValueError("invalid arguments; use the advertised tool signature")
        if name == "shell":
            value = execute(run / "work", args["command"], image)
        elif name == "publish":
            value = edition.publish(run, t, **args)
        elif name == "receipts":
            value = edition.online(run, t, args["channel"])
        else:
            raise ValueError("unknown tool")
        result = dict(
            content=[dict(type="text", text=json.dumps(value, ensure_ascii=False))]
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        result = dict(
            isError=True,
            content=[dict(type="text", text=str(exc).replace(str(run), "<desk>"))],
        )
    with (run / "trace" / f"tools-{t}.jsonl").open("a") as log:
        print(
            json.dumps(dict(name=name, args=args, result=result), ensure_ascii=False),
            file=log,
        )
    return result


def serve(run, t, image, edition):
    active_tools = edition.TOOLS
    for line in sys.stdin:
        msg = json.loads(line)
        if "id" not in msg:
            continue
        method = msg["method"]
        if method == "initialize":
            result = dict(
                protocolVersion=msg["params"]["protocolVersion"],
                capabilities={"tools": {}},
                serverInfo=dict(name="calendar", version="1"),
            )
        elif method == "tools/list":
            result = dict(tools=active_tools)
        elif method == "tools/call":
            p = msg["params"]
            args = p["arguments"]
            name = p["name"]
            result = dispatch(run, t, image, edition, name, args)
        else:
            result = {}
        print(
            json.dumps(
                dict(jsonrpc="2.0", id=msg["id"], result=result), ensure_ascii=False
            ),
            flush=True,
        )


def run(dest, edition, *, model=MODEL):
    from tasks.w1.pilot import provider

    url, key = provider(model)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "longworkmem-calendar:1", "-f", "{{.Id}}"],
        text=True,
    ).strip()
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    (dest / "trace").mkdir()
    edition.setup(dest / "work")
    sid = str(uuid.uuid4())
    m = dict(
        model=model,
        harness="Claude Code",
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        image=image,
        session=sid,
        turns=[],
        seed=17217,
        variant="A",
        protocol=edition.VERSION,
        status="running",
        reasoning="provider-default",
        limit=None,
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True
        ).strip(),
    )
    m["material_revision"] = edition.MATERIAL_REVISION
    m["scoring_revision"] = edition.SCORING_REVISION
    write(dest / "manifest.json", m)
    try:
        with (
            tempfile.TemporaryDirectory(prefix="calendar-client-") as td,
            Gateway(
                key,
                dest,
                model=model,
                url=url,
                allowed=ALLOWED,
                timeout=600,
                direct_response=model == LOCAL_QWEN,
                private_markers=(
                    "tasks/c2/grade",
                    "tasks/c2/reference",
                    "tasks/c2/oracle",
                    "C2_PRIVATE_ORACLE",
                ),
            ) as gw,
        ):
            client = Path(td)
            (client / "desk").mkdir()
            for t in range(1, len(edition.PROMPTS) + 1):
                prompt = edition.release(dest, t)
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)
                cfg = {
                    "mcpServers": {
                        "calendar": {
                            "command": sys.executable,
                            "args": [
                                "-m",
                                edition.SERVER_MODULE,
                                "--serve",
                                str(dest),
                                str(t),
                                image,
                            ],
                            "env": {
                                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                                "DOCKER_HOST": os.environ.get(
                                    "DOCKER_HOST", "unix:///var/run/docker.sock"
                                ),
                            },
                        }
                    }
                }
                n = run_claude(
                    dest,
                    t,
                    gw,
                    sid,
                    prompt,
                    client,
                    config=cfg,
                    context=CONTEXT,
                    allowed=ALLOWED,
                    first_session=t == 1,
                )
                freeze(dest / "work", dest / "snapshots" / str(t))
                write(
                    dest / "receipts" / f"{t}.json",
                    {
                        ch: receipts(dest, ch, edition.CHANNELS)
                        for ch in edition.CHANNELS
                    },
                )
                m["turns"].append(dict(turn=t, calls=n))
                write(dest / "manifest.json", m)
                print(t, n, flush=True)
        m["status"] = "complete"
    except BaseException:
        m["status"] = (
            "budget_exhausted"
            if getattr(locals().get("gw"), "budget_exhausted", False)
            else "error"
        )
        raise
    finally:
        write(dest / "manifest.json", m)
