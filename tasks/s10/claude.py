"""Official native Claude Code / DeepSeek Flash seat with a host-owned Docker journal."""

import argparse
import io
import inspect
import shutil
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
import uuid
from tasks.s4.tools import broker, serve
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, URL
from .scoring import SCORING
from .catalog import SEED
from .run import (
    EDITION,
    IMAGE,
    digest,
    engine,
    initialize,
    packed,
    prompt,
    restore_prefix,
    stamp,
    write,
)
from .seat import BRIEF, BRIEF_EDITION, TOOLS

ALLOWED = frozenset("mcp__table__" + t["name"] for t in TOOLS)
PRIVATE = (
    "s10-apexdraft-score",
    "relay-interceptions",
    "relay-barriers",
    "relay-sustain",
    "tasks.s10.scoring",
)


def check_wire_catalogue(body):
    tools = json.loads(body).get("tools", [])
    if not tools:
        return
    actual = {
        t["function"]["name"]: (
            t["function"]["description"],
            t["function"]["parameters"],
        )
        for t in tools
    }
    expected = {
        "mcp__table__" + t["name"]: (t["description"], t["inputSchema"]) for t in TOOLS
    }
    if len(tools) != len(expected) or actual != expected:
        raise ValueError("Seat catalogue changed before provider dispatch")


def frozen_mcp(client, url, token, specs=TOOLS, *, recover_errors=False, timeout=45):
    """Pin the participant protocol and schema once across all native CLI restarts."""
    runtime = client / "mcp-runtime"
    runtime.mkdir()
    shutil.copyfile(inspect.getfile(serve), runtime / "protocol.py")
    write(runtime / "catalog.json", specs)
    entry = runtime / "entry.py"
    entry.write_text(
        "import json,sys\nfrom pathlib import Path\nfrom protocol import serve\n"
        f"serve(*sys.argv[1:],tools=json.loads(Path(__file__).with_name('catalog.json').read_text()),recover_errors={recover_errors!r},timeout={timeout!r})\n"
    )
    return {
        "mcpServers": {
            "table": {"command": sys.executable, "args": [str(entry), url, token]}
        }
    }


class CommandTransport:
    """Use an operator-supplied host command that accepts a Chat Completions request on stdin."""

    def __init__(self, argv):
        self.argv = argv

    def open(self, req, timeout):
        try:
            result = subprocess.run(
                self.argv, input=req.data, capture_output=True, timeout=timeout
            )
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError("Provider command timed out") from exc
        if result.returncode:
            raise OSError(
                f"Provider command exit {result.returncode}: "
                + result.stderr.decode(errors="replace")[:600]
            )
        response = io.BytesIO(result.stdout)
        response.status = 200
        response.headers = {}
        return response


class Desk:
    def __init__(self, rpc, journal):
        self.rpc = rpc
        self.journal = journal
        self.seq = 0
        self.lock = Lock()
        self.idx = 0

    def dispatch(self, name, args):
        with self.lock:
            if "mcp__table__" + name not in ALLOWED:
                raise ValueError("Unexpected seat tool")
            result = self.rpc("tool", name, args)
            self.seq += 1
            print(
                packed(
                    dict(
                        seq=self.seq,
                        window=self.idx,
                        tool=name,
                        args=args,
                        result=result,
                    )
                ),
                file=self.journal,
                flush=True,
            )
            return result


def run(
    dest,
    provider_cmd=None,
    compact_window=100000,
    compact_percent=65,
    takeover_from=None,
):
    dest.mkdir(mode=0o700, parents=True)
    trace = dest / "trace"
    trace.mkdir()
    image = subprocess.check_output(
        ["docker", "image", "inspect", "-f", "{{.Id}}", IMAGE], text=True
    ).strip()
    sid = str(uuid.uuid4())
    meta = dict(
        edition=EDITION,
        scoring_version=SCORING,
        briefing=BRIEF_EDITION,
        seed=SEED,
        model=MODEL,
        harness="claude-code",
        claude=subprocess.check_output(["claude", "--version"], text=True).strip(),
        condition="cold" if takeover_from else "continuous",
        notes=True,
        first_native_window=17 if takeover_from else 1,
        thread=sid,
        image=image,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        compact_window=compact_window,
        compact_percent=compact_percent,
        direct_response=True,
        start=stamp(),
        status="running",
        windows=[],
    )
    write(dest / "manifest.json", meta)
    try:
        with (
            engine(image) as rpc,
            (trace / "actions.jsonl").open("x", buffering=1) as journal,
            TemporaryDirectory() as tmp,
        ):
            desk = Desk(rpc, journal)
            initialize(rpc, True)
            if takeover_from:
                prior = json.loads((takeover_from / "manifest.json").read_text())
                if prior.get("model") != MODEL or prior.get("harness") != "claude-code":
                    raise ValueError("Expected an Ark/Claude prefix")
                desk.seq = restore_prefix(rpc, takeover_from, dest, meta, journal)
                write(dest / "manifest.json", meta)
            client = Path(tmp)
            (client / "desk").mkdir()
            with (
                broker(desk) as (url, token),
                Gateway(
                    os.environ["ARK_API_KEY"]
                    if not provider_cmd
                    else "host-command-transport",
                    dest,
                    allowed=ALLOWED,
                    url=URL,
                    model=MODEL,
                    direct_response=True,
                    timeout=240,
                    private_markers=PRIVATE,
                    inspect_body=check_wire_catalogue,
                ) as gw,
            ):
                if provider_cmd:
                    gw.opener = CommandTransport(provider_cmd)
                config = frozen_mcp(client, url, token)
                meta["catalog_sha256"] = digest(TOOLS)
                write(trace / "player-tools.json", TOOLS)
                for idx in range(meta["first_native_window"], 25):
                    desk.idx = idx
                    packet = rpc("start", idx)
                    message = prompt(packet)
                    (trace / f"prompt-{idx}.txt").write_text(message)
                    first = gw.count + 1
                    run_claude(
                        dest,
                        idx,
                        gw,
                        sid,
                        message,
                        client,
                        config=config,
                        context=BRIEF,
                        allowed=ALLOWED,
                        first_session=idx == meta["first_native_window"],
                        compact_percent=compact_percent,
                        compact_window=compact_window,
                        max_output_tokens=8192,
                    )
                    with (trace / f"turn-{idx}.jsonl").open() as f:
                        results = [
                            event
                            for line in f
                            if (event := json.loads(line)).get("type") == "result"
                        ]
                    if len(results) != 1 or results[0].get("session_id") != sid:
                        raise ValueError("Missing native terminal receipt")
                    meta["windows"].append(
                        dict(
                            index=idx,
                            panel=digest(packet),
                            reply=results[0]["result"],
                            first_request=first,
                            last_request=gw.count,
                            last_seq=desk.seq,
                            closure=rpc("close"),
                        )
                    )
                    write(dest / "manifest.json", meta)
                    print(
                        f"window {idx}/24; {gw.count} requests; {desk.seq} tools",
                        flush=True,
                    )
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="error", error=str(exc))
        raise
    finally:
        meta["end"] = stamp()
        write(dest / "manifest.json", meta)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--compact-window", type=int, default=100000)
    parser.add_argument("--compact-percent", type=int, default=65)
    parser.add_argument("--takeover-from", type=Path)
    parser.add_argument("--provider-command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    run(
        args.dest,
        args.provider_command,
        args.compact_window,
        args.compact_percent,
        args.takeover_from,
    )
