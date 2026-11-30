"""Run the fixed 80-watch S8 voyage."""

import argparse
import json
import os
import subprocess
import sys
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.s4.records import write
from tasks.s4.tools import ALLOWED, broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, URL, Gateway

from .orders import BRIEFING_EDITION, FIELD_MANUAL, PROTOCOL, TOTAL, prompt
from .world import fingerprint

IMAGE = "longworkmem-tidal:80"


def order(t, panel):
    brief = prompt(t)
    return (
        brief
        + "\nLive panel: "
        + json.dumps(panel, sort_keys=True, separators=(",", ":"))
    )


class Desk:
    def __init__(self, proc, trace):
        self.proc = proc
        self.trace = trace
        self.seq = 0
        self.lock = threading.Lock()

    def rpc(self, *args):
        self.proc.stdin.write(json.dumps(args) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("Tidal engine exited")
        return json.loads(line)

    def start(self, t):
        self.t = t
        return (
            self.rpc("start", t)
            if t
            else {"station": "pilot briefing", "sailings": "closed"}
        )

    def dispatch(self, name, args):
        with self.lock:
            if self.t == 0 and name != "notes":
                result = {"status": "briefing only; dispatch opens next watch"}
            else:
                result = self.rpc("tool", name, args)
            self.seq += 1
            with (self.trace / "mcp.jsonl").open("a") as f:
                print(
                    json.dumps(
                        {
                            "seq": self.seq,
                            "table": "harbour",
                            "phase": str(self.t),
                            "tool": name,
                            "args": args,
                            "result": result,
                        },
                        ensure_ascii=False,
                    ),
                    file=f,
                )
            return result


@contextmanager
def engine(trace, image):
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "128m",
        "--pids-limit",
        "32",
        image,
    ]
    with subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        try:
            desk = Desk(proc, trace)
            desk.rpc("init")
            yield desk
        finally:
            proc.stdin.close()
            proc.wait(timeout=15)
            if proc.returncode:
                raise RuntimeError("Engine failed")


def run(d, upstream, key):
    d.mkdir(parents=True, mode=0o700)
    trace = d / "trace"
    trace.mkdir()
    (trace / "mcp.jsonl").touch()
    sid = str(uuid.uuid4())
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
    ).strip()
    meta = {
        "protocol": PROTOCOL,
        "harness": "claude-code",
        "briefing": BRIEFING_EDITION,
        "model": MODEL,
        "status": "running",
        "image": image,
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "claude": subprocess.check_output(["claude", "--version"], text=True).strip(),
        "start": datetime.now(UTC).isoformat(),
        "blocks": [],
    }
    write(d / "manifest.json", meta)
    try:
        with (
            engine(trace, image) as desk,
            broker(desk) as (url, token),
            Gateway(
                key,
                d,
                allowed=ALLOWED,
                url=upstream,
                model=MODEL,
                direct_response=True,
                timeout=135,
                private_markers=(
                    "TIDAL_GRADER_PRIVATE",
                    str(Path(__file__).resolve().parents[2]),
                ),
            ) as gw,
            TemporaryDirectory() as tmp,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()
            cfg = {
                "mcpServers": {
                    "table": {
                        "command": sys.executable,
                        "args": ["-m", "tasks.s8.interface", url, token],
                        "env": {"PYTHONPATH": str(Path(__file__).resolve().parents[2])},
                    }
                }
            }
            for i in range(1,TOTAL+1):
                t=i
                panel = desk.start(t)
                task = order(t, panel)
                (trace / f"prompt-{i}.txt").write_text(task)
                b = {
                    "index": i,
                    "phase": str(t),
                    "table": "harbour",
                    "session": sid,
                    "first_session": i == 1,
                    "first_request": gw.count + 1,
                    "first_tool": desk.seq + 1,
                    "start_position": desk.seq,
                    "panel_hash": fingerprint(panel),
                }
                meta["blocks"].append(b)
                write(d / "manifest.json", meta)
                run_claude(
                    d,
                    i,
                    gw,
                    sid,
                    task,
                    client,
                    config=cfg,
                    context=FIELD_MANUAL,
                    allowed=ALLOWED,
                    first_session=i == 1,
                )
                b.update(
                    last_request=gw.count, last_tool=desk.seq, end_position=desk.seq
                )
                write(d / "manifest.json", meta)
                print(f"watch {t}: {gw.count} requests, {desk.seq} tools", flush=True)
        meta["status"] = "complete"
    except BaseException as e:
        meta.update(status="error", error_type=type(e).__name__)
        raise
    finally:
        meta["end"] = datetime.now(UTC).isoformat()
        write(d / "manifest.json", meta)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--upstream", default=URL)
    args = p.parse_args()
    run(args.dest, args.upstream, os.environ["ARK_API_KEY"])


if __name__ == "__main__":
    main()
