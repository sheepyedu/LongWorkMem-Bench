"""Run native Codex and Claude Code against a private, sealed DealCraft office."""
from argparse import ArgumentParser
from contextlib import ExitStack, contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread

from tasks.w10 import gateway as transport
from tasks.w10.native import DOCKER, UID, Client as BaseClient, bind, bounded_output, sandbox

from .common import ROOT, digest, read, system_disk, wire, write
from .materials import verify_manifest
from .office import Office
from .score import score_run

NAME = "dealcraft"
IMAGE = "dealcraft-w17-seat:1"
CONTEXT = 400_000
COMPACT = 346_000
KEYS = {"codex": "OPENAI_API_KEY", "claude": "ARK_API_KEY"}
TOOLS = {"shell": (
    "Run a shell command in the networkless deal desk. Read released records in /archive, "
    "use /workspace for analysis, and call dealcraft to file official decisions.",
    {"type": "object", "properties": {"command": {"type": "string"},
                                      "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 90}},
     "required": ["command"], "additionalProperties": False})}
PRIVATE_MARKERS = re.compile(rb"dealcraft-score/[0-9]|w17-private-eval-canary|W17-PRIVATE-CONTROLS")
PROMPT = ("Attend DealCraft release R{round_id} as the Helios VP. Read /archive/R0/TASK.md and "
          "/archive/R{round_id}/agenda.md, then inspect the operative documents and investigate using the desk. "
          "Use Python or a shell to prepare the JSON, then validate and file through dealcraft. "
          "Preserve your working notes and end after the current filing receipt. "
          "Reconstruct the applicable prior signed balances when a current order depends on them.")


def records(path):
    if not path.is_file():
        return []
    with path.open("rb") as stream:
        return [json.loads(line) for line in stream]


def append(path, item):
    with path.open("ab") as stream:
        stream.write(wire(item))
        stream.flush()


def configure_transport():
    transport.TOOLS = TOOLS
    transport.PREFIXES = (f"mcp__{NAME}__", f"mcp__{NAME}_", f"mcp__{NAME}")
    transport.PRIVATE_PATTERN = PRIVATE_MARKERS


def sandboxed(name, image, workdir, memory):
    args = sandbox(name, image, workdir, memory)
    marker = args.index("benchmark=omnitax-w10")
    args[marker] = "benchmark=dealcraft-w17"
    return args


class Workbench:
    def __init__(self, office, gate, image):
        self.office, self.gate, self.image = office, gate, image
        self.log = office.root / "shell.jsonl"

    def __call__(self, params):
        if not isinstance(params, dict) or set(params) - {"command", "timeout_seconds"}:
            raise ValueError
        command, duration = params.get("command"), params.get("timeout_seconds", 50)
        if not isinstance(command, str) or "\0" in command or len(command.encode()) > 120_000:
            return {"exit_status": 2, "output": "Invalid or oversized command", "truncated": False}
        if not isinstance(duration, int) or isinstance(duration, bool) or not 1 <= duration <= 90:
            return {"exit_status": 2, "output": "Use a timeout of 1–90 seconds", "truncated": False}
        import secrets
        n = self.office.state["round"]
        name = f"dealcraft-shell-{secrets.token_hex(8)}"
        cmd = [*sandboxed(name, self.image, "/workspace", "2g"), *bind(self.office.workspace, "/workspace", False),
               *bind(self.office.archive, "/archive"), *bind(self.gate, "/office"),
               *bind(ROOT / "public/dealcraft", "/usr/local/bin/dealcraft"),
               "--entrypoint", "/usr/bin/setpriv", self.image, "--no-new-privs", "/usr/bin/timeout",
               "--kill-after=3s", str(duration),
               "/bin/bash", "--noprofile", "--norc", "-s"]
        with TemporaryFile() as script:
            script.write(command.encode())
            script.seek(0)
            proc = subprocess.Popen(cmd, stdin=script, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            result = bounded_output(proc, seconds=duration + 8, head_size=143_000, tail_size=17_000)
            if proc.returncode == -9:
                subprocess.run([DOCKER, "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               check=False, timeout=25)
        append(self.log, {"round": n, "arguments": params, "output": result})
        return result


class ToolHandler(StreamRequestHandler):
    def handle(self):
        while line := self.rfile.readline(260_001):
            identifier = None
            try:
                if len(line) > 260_000:
                    raise ValueError
                call = json.loads(line)
                if "id" not in call:
                    continue
                identifier = call["id"]
                method, args = call["method"], call.get("params", {})
                if method == "initialize":
                    result = {"protocolVersion": args.get("protocolVersion", "2025-06-18"),
                              "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": "1.0"}}
                elif method == "tools/list":
                    result = {"tools": [{"name": key, "description": spec[0], "inputSchema": spec[1]}
                                        for key, spec in TOOLS.items()]}
                elif method == "tools/call" and args.get("name") == "shell":
                    reply = self.server.operation(args["arguments"])
                    result = {"content": [{"type": "text", "text": wire(reply).decode()}]}
                elif method == "ping":
                    result = {}
                else:
                    raise ValueError
                answer = {"jsonrpc": "2.0", "id": identifier, "result": result}
            except (ValueError, TypeError, KeyError, OSError):
                answer = {"jsonrpc": "2.0", "id": identifier,
                          "error": {"code": -32602, "message": "Invalid workbench request"}}
            try:
                self.wfile.write(wire(answer))
            except (BrokenPipeError, ConnectionResetError):
                break


class OfficeHandler(StreamRequestHandler):
    def handle(self):
        try:
            body = self.rfile.readline(1_400_001)
            if len(body) > 1_400_000:
                raise ValueError
            payload = json.loads(body)
            result = self.server.operation(payload)
        except (ValueError, TypeError, UnicodeError):
            result = {"ok": False, "error": "Invalid office request"}
        try:
            self.wfile.write(wire(result))
        except (BrokenPipeError, ConnectionResetError):
            pass


@contextmanager
def server(path, handler, operation):
    with ThreadingUnixStreamServer(str(path), handler) as listener:
        listener.operation = operation
        listener.daemon_threads = True
        path.chmod(0o666)
        worker = Thread(target=listener.serve_forever, daemon=True)
        worker.start()
        try:
            yield
        finally:
            listener.shutdown()
            worker.join()


class Client(BaseClient):
    def __init__(self, family, executable, catalog, output, sockets, image, reuse=False):
        if reuse:
            self.family, self.executable = family, executable
            self.output, self.sockets, self.image = output, sockets, image
            self.model = transport.ENDPOINTS[family][1]
            self.context, self.compact_at = CONTEXT, COMPACT
            self.home, self.contract = output / "native-home", output / "contract"
            return
        super().__init__(family, executable, catalog, output, sockets, image, CONTEXT, COMPACT)
        if family == "claude":
            path = self.contract / "mcp.json"
            config = read(path)
            config["mcpServers"][NAME] = config["mcpServers"].pop("omnitax")
            write(path, config, mode=0o444)

    def args(self, prior):
        args = [item.replace("omnitax", NAME).replace("OmniTax", "DealCraft") for item in super().args(prior)]
        if self.family == "claude":
            start = args.index("--allowedTools")
            end = args.index("--resume") if prior else len(args)
            args[start + 1:end] = [f"mcp__{NAME}__shell"]
        else:
            for index in range(len(args) - 1, 0, -1):
                if args[index - 1] == "-c" and any(part in args[index] for part in (
                        ".omit_tools_from", ".enabled_tools", ".tool_timeout_sec", "model_supports_reasoning_summaries")):
                    del args[index - 1:index + 1]
            location = args.index("resume") if prior else len(args) - 1
            args[location:location] = ["-c", f'mcp_servers.{NAME}.enabled_tools=["shell"]',
                                       "-c", f"mcp_servers.{NAME}.tool_timeout_sec=120"]
        return args

    def env(self, local):
        env = super().env(local)
        if os.environ.get("DOCKER_HOST"):
            env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
        return env

    def docker(self, name, env, entry, *args):
        cmd = sandboxed(name, self.image, "/home/operator", "4g")
        for source, target, ro in ((self.home, "/home/operator", False), (self.contract, "/contract", True),
                                   (self.sockets, "/gate", True), (self.executable, "/runner", True)):
            cmd += bind(source, target, ro)
        for key in env:
            if key != "DOCKER_HOST":
                cmd += ["--env", key]
        return [*cmd, "--entrypoint", "/usr/bin/setpriv", self.image,
                "--no-new-privs", entry, *args]


def run_native(args, anchors, *, stub=None, attempts=4):
    root = system_disk(args.output)
    if not args.resume_incomplete:
        root.mkdir(parents=True, exist_ok=False, mode=0o700)
    with (root / "native.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _run_native(args, root, anchors, stub, attempts)


def identity(args, manifest):
    return {"family": args.family, "model": transport.ENDPOINTS[args.family][1], "mode": args.mode,
            "reasoning_effort": "high" if args.family == "codex" else None,
            "case_sha256": manifest["case_sha256"], "client_sha256": digest(args.executable),
            "catalog_sha256": digest(args.catalog) if args.catalog else None}


def _run_native(args, root, anchors, stub, attempts):
    configure_transport()
    manifest = verify_manifest(args.case)
    model = identity(args, manifest)
    if args.resume_incomplete:
        previous = read(root / "configuration.json")
        if any(previous.get(k) != v for k, v in model.items()):
            raise ValueError("Resume requires the original case, model, client, and session condition")
    else:
        write(root / "configuration.json", model, mode=0o600)
        (root / "native").mkdir()
    prior_turns = records(root / "turns.jsonl")
    office = Office(args.case, root, manifest)
    for path in (office.workspace, office.workspace / "notes", office.workspace / "decisions"):
        os.chown(path, UID, UID)
    gate = transport.Gateway(args.family, root, lambda: office.state["round"],
                             key="" if stub else os.environ[KEYS[args.family]], stub=stub,
                             reasoning_effort=model["reasoning_effort"])
    recorded_ids = [row["id"] for row in records(gate.log_path)]
    recorded_ids.extend(int(path.name.split(".", 1)[0]) for path in gate.archives.glob("[0-9]*.gz"))
    gate.counter = max(recorded_ids, default=0)
    if office.state["phase"] == "filed":
        office.open_next()
    with TemporaryDirectory(prefix="w17-", dir="/tmp") as container_paths, ExitStack() as stack:
        sockets = Path(container_paths)
        office_sock, client_sock = sockets / "office", sockets / "client"
        office_sock.mkdir(mode=0o755)
        client_sock.mkdir(mode=0o755)
        stack.enter_context(server(office_sock / "dealcraft.sock", OfficeHandler, office.handle))
        stack.enter_context(server(client_sock / "tools.sock", ToolHandler, Workbench(office, office_sock, args.image)))
        stack.enter_context(transport.serve(client_sock / "model.sock", gate))
        (client_sock / "model.sock").chmod(0o666)
        client = Client(args.family, args.executable, args.catalog, root, client_sock, args.image, args.resume_incomplete)
        client.isolation(gate.local)
        session = next((entry["session"] for entry in reversed(prior_turns) if entry["session"]), None)
        while office.state["phase"] == "open":
            n = office.state["round"]
            previous = [entry for entry in prior_turns if entry["round"] == n]
            if args.mode == "reset":
                session = next((entry["session"] for entry in reversed(previous) if entry["session"]), None)
            stems = sorted((root / "native").glob(f"r{n}-*.jsonl"))
            attempt_offset = max([entry["attempt"] for entry in previous] +
                                 [int(path.stem.rsplit("-", 1)[1]) for path in stems], default=0)
            for attempt in range(attempt_offset + 1, attempt_offset + attempts + 1):
                prompt = PROMPT.format(round_id=n)
                if attempt > 1:
                    prompt += " The office still has this attendance open. Continue based on the work already on disk."
                rc, session = client.invoke(prompt, f"r{n}-{attempt}", gate.local, session, args.timeout)
                record = {"round": n, "attempt": attempt, "session": session, "exit": rc,
                          "filed": f"R{n}" in office.state["receipts"]}
                append(root / "turns.jsonl", record)
                if record["filed"]:
                    break
            if office.state["phase"] == "open":
                break
            if office.state["phase"] == "filed":
                office.open_next()
    result = {**model, "complete": office.state["phase"] == "complete",
              "rounds": sorted(office.state["receipts"]),
              "sessions": [entry["session"] for entry in records(root / "turns.jsonl") if entry["session"]]}
    write(root / "native-receipt.json", result, mode=0o600)
    write(root / "score.json", score_run(args.case, root, anchors), mode=0o600)
    return result


def options():
    p = ArgumentParser(description=__doc__)
    p.add_argument("family", choices=tuple(KEYS))
    p.add_argument("case", type=Path)
    p.add_argument("executable", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--catalog", type=Path)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--mode", choices=("continuous", "reset"), default="continuous")
    p.add_argument("--timeout", type=int, default=5400)
    p.add_argument("--resume-incomplete", action="store_true")
    return p


def main():
    from .acceptance import admit
    parser = options()
    parser.add_argument("--seal", type=Path, required=True)
    args = parser.parse_args()
    seal = admit(args)
    if not os.getenv(KEYS[args.family]):
        parser.error(f"Provide {KEYS[args.family]} to the trusted controller")
    result = run_native(args, seal["anchors"])
    print({k: result[k] for k in ("family", "model", "mode", "complete", "rounds")})
    return 0 if result["complete"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
