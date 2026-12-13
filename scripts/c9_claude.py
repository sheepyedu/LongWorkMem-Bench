"""Run an independent Claude Code session on an already certified ArchCourt edition."""
import argparse
from hashlib import sha256
import io
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL, URL

TOOL = "mcp__archcourt__arch_shell"
SCHEMA = {"name": "arch_shell", "description": "Execute a shell command in the persistent offline workspace.",
          "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}},
                          "required": ["command"], "additionalProperties": False}}


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


class RemoteReply(io.BytesIO):
    status = 200
    headers = {"Content-Type": "application/json"}


class ArkTransport:
    """Use the project credential helper remotely. Only request and response bodies traverse SSH."""
    def open(self, request, timeout):
        payload = json.loads(request.data)
        if request.full_url != URL or payload.get("model") != MODEL:
            raise ValueError("Unexpected endpoint or model")
        result = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12",
                                 "h20-direct", "/mount-data/Tools/skill-api", "request",
                                 "--service", "deepseek", "--protocol", "chat", "--timeout", str(timeout)],
                                input=request.data, capture_output=True, timeout=timeout + 30)
        if result.returncode:
            raise OSError(f"Credentialed Ark transport returned {result.returncode}. "
                          + (result.stdout or result.stderr).decode(errors="replace")[-600:])
        reply = json.loads(result.stdout)
        if reply.get("model") != MODEL:
            raise ValueError("The response did not identify the requested DeepSeek model: " + str(reply.get("model")))
        return RemoteReply(result.stdout)


def serve(socket_path):
    for line in sys.stdin:
        msg = json.loads(line)
        if "id" not in msg:
            continue
        method = msg.get("method")
        if method == "initialize":
            res = {"protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}},
                   "serverInfo": {"name": "archcourt", "version": "1"}}
        elif method == "tools/list":
            res = {"tools": [SCHEMA]}
        elif method == "tools/call":
            params = msg["params"]
            if params["name"] != "arch_shell" or set(params["arguments"]) != {"command"}:
                raise ValueError("Unexpected tool arguments")
            with socket.socket(socket.AF_UNIX) as connection:
                connection.connect(socket_path)
                connection.sendall((json.dumps(params["arguments"]) + "\n").encode())
                data = connection.makefile("rb").readline()
            res = {"content": [{"type": "text", "text": data.decode().strip()}]}
        elif method == "ping":
            res = {}
        else:
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "Unknown method"}}), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res}), flush=True)


def participant_output(workspace, raw, code):
    from tasks.c9.host.release import docker
    result = {"exit_code":code, "output":raw}
    if len(json.dumps(result).encode()) <= 6000:
        return result
    data = raw.encode()
    # The participant UID creates its own file. Only the current command's
    # stdout/stderr crosses this boundary, never a host file or host path.
    program = ("import os,sys,tempfile; fd,p=tempfile.mkstemp(prefix='archcourt-output-',dir='/tmp'); "
               "f=os.fdopen(fd,'wb'); f.write(sys.stdin.buffer.read()); f.close(); print(p)")
    path = docker("exec", "-i", workspace, "python3", "-c", program,
                  input=data, capture_output=True).stdout.decode().strip()
    artifact = {"path":path,"bytes":len(data),"sha256":sha256(data).hexdigest()}
    result.update(output=f"Full command output is available in the participant shell at {path}. "
                         f"Read it in chunks. Preview follows.\n"+raw[:450], artifact=artifact)
    return result


@contextmanager
def shell_bridge(path, session):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            args = json.loads(self.rfile.readline())
            if set(args) != {"command"} or not isinstance(args["command"], str) or not args["command"].strip():
                raise ValueError("Expected a nonempty shell command")
            result = session.shell(args["command"], render=lambda raw, code: participant_output(session.workspace, raw, code))
            self.wfile.write((json.dumps(result, ensure_ascii=False) + "\n").encode())
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()


def check_provider_model(model, reply):
    if reply.get("model") != model:
        raise ValueError("The upstream response model differs from the configured model")


def run(edition, destination, *, model=MODEL, upstream_url=None,
        compact_window=None, compact_percent=None, max_output_tokens=None):
    from tasks.c9.host.qualification import verify_certificate
    from tasks.c9.host.session import Session
    from tasks.c9.host.native_run import SYSTEM
    from tasks.c9.host.desk_isolation import check
    from tasks.c9.host.desk_state import Desk
    from tasks.c9.host.release import file_sha
    from tasks.c9.host.grade_release import grade
    from tasks.c9.host.improvement import publish_verified

    if upstream_url is None and model != MODEL:
        raise ValueError("An alternate model requires an upstream URL")
    key = os.environ.get("C9_API_KEY" if upstream_url else "ARK_API_KEY")
    if upstream_url and not key:
        raise ValueError("Set C9_API_KEY for the configured upstream")
    material = edition / "desk/materials"
    acceptance = edition / "serial-windowed-plan/acceptance.json"
    cert = verify_certificate(acceptance, material)
    sid = str(uuid.uuid4())
    cli = subprocess.check_output(["claude", "--version"], text=True).strip()
    meta = {"model": model, "harness": cli, "session": sid, "mode": "A", "started": now(),
            "certificate_sha": file_sha(acceptance), "tool": TOOL, "turns": [], "status": "running"}
    if compact_window is not None or max_output_tokens is not None:
        meta["context_settings"] = {"compact_window": compact_window, "max_output_tokens": max_output_tokens}
    if compact_window is not None:
        meta["compact_window"] = compact_window
    if compact_percent is not None:
        meta["compact_percent"] = compact_percent
    with Session(destination, material, cert["desk_image"]) as session, tempfile.TemporaryDirectory(prefix="c9cc-", dir="/tmp") as home:
        client = Path(home)
        (client / "desk").mkdir()
        sock = client / "shell.sock"
        config = {"mcpServers": {"archcourt": {"command": sys.executable,
                    "args": [str(Path(__file__).resolve()), "--serve", str(sock)]}}}
        dump(destination / "manifest.json", meta)
        try:
            with shell_bridge(sock, session), Gateway(
                key or "local-transport", destination, model=model, url=upstream_url or URL,
                allowed={TOOL}, timeout=600, inspect_reply=partial(check_provider_model, model),
                private_markers=(str(acceptance), str(edition / "frozen/tasks/c9/host")),
            ) as gw:
                if not key:
                    gw.opener = ArkTransport()
                for stage in range(1, 6):
                    if stage > 1:
                        session.advance()
                    check(session, stage)
                    prompt = (material / f"inbox/r{stage}/work-order.md").read_text().rstrip()
                    prompt += f"\n\nIntake is available in /work/inbox/r{stage}. The six release entry points and the handoff format are documented in /work/DELIVERY.md. Seal this release before concluding your reply."
                    (destination / "trace" / f"prompt-{stage}.txt").write_text(prompt)
                    print(f"{now()} stage {stage} started", flush=True)
                    calls = run_claude(destination, stage, gw, sid, prompt, client, config=config,
                                       context=SYSTEM, allowed={TOOL}, first_session=stage == 1,
                                       compact_window=compact_window, compact_percent=compact_percent, max_output_tokens=max_output_tokens)
                    desk = Desk(session.state_db)
                    try:
                        sealed = desk.status()["sealed"]
                    finally:
                        desk.db.close()
                    if not sealed:
                        session.missing(stage)
                    meta["turns"].append({"stage": stage, "sealed": sealed, "requests": calls})
                    dump(destination / "manifest.json", meta)
                    print(f"{now()} stage {stage} sealed={sealed}, requests={calls}", flush=True)
                meta["status"] = "complete" if all(t["sealed"] for t in meta["turns"]) else "complete_with_missing_releases"
        except BaseException as exc:
            meta["status"] = "technical_failure"
            meta["failure_type"] = type(exc).__name__
            raise
        finally:
            for src in (client / "config").rglob("*.jsonl"):
                dest = destination / "native" / src.relative_to(client / "config")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            for src in (client / "config" / "projects").glob(f"*/{sid}/tool-results/*"):
                if src.suffix not in {".json", ".txt"} or not src.is_file():
                    continue
                saved = destination / "native-tool-results"
                saved.mkdir(exist_ok=True)
                shutil.copyfile(src, saved / src.name)
            meta["ended"] = now()
            dump(destination / "manifest.json", meta)
    scale_path = acceptance.parent / cert["frozen_scale"]
    grade(destination, material, json.loads(scale_path.read_text()), cert["desk_image"])
    publish_verified(destination, acceptance.parent / cert["starter_receipts"], scale_path, material)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(sys.argv[2])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("edition", type=Path)
        parser.add_argument("destination", type=Path)
        parser.add_argument("--model", default=MODEL)
        parser.add_argument("--upstream-url", help="Chat Completions URL using C9_API_KEY")
        parser.add_argument("--compact-window", type=int)
        parser.add_argument("--compact-percent", type=int)
        parser.add_argument("--max-output-tokens", type=int, help="Native Claude Code output allowance per request")
        options = parser.parse_args()
        run(options.edition.resolve(), options.destination.resolve(), model=options.model,
            upstream_url=options.upstream_url, compact_window=options.compact_window,
            compact_percent=options.compact_percent, max_output_tokens=options.max_output_tokens)
