"""Run a native participant behind the same sealed FedProcure workbench."""

from argparse import ArgumentParser
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread

from tasks.w10 import gateway as transport
from tasks.w10.native import (DOCKER, UID, Client as W10Client, bind, bounded_output,
                              sandbox)

from .common import ROOT, append, encode, file_digest, load, save, system_disk
from .office import Office, verify_manifest
from .score import score_run


IMAGE = "fedprocure-w16-seat:1"
NAME = "fedprocure"
WINDOW = 400_000
COMPACT = 352_000
KEYS = {"codex": "OPENAI_API_KEY", "claude": "ARK_API_KEY"}
TOOLS = {"shell": (
    "Run a shell command in the networkless procurement workspace. Read records under /archive, "
    "write working notes and filings under /workspace, and use fedprocure for official operations.",
    {"type": "object", "properties": {"command": {"type": "string"},
        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 90}},
     "required": ["command"], "additionalProperties": False},
)}
PROMPT = (
    "Attend release R{round_id} of RFP-RGTMA-26-0419 as the Chief Source Selection & Contracting Officer. "
    "Use the shell to read /archive/R0/TASK.md, /archive/R{round_id}/agenda.md, the released records and "
    "the current procurement panel. Reconcile the actual documentary record and file this release through "
    "fedprocure. Preserve your working notes in /workspace and stop after the filing receipt. "
    "When investigating, corroborate material propositions across original records and cite their exhibit IDs."
)


@dataclass(frozen=True)
class RuntimeProfile:
    office: object = Office
    verify_case: object = verify_manifest
    score: object = score_run
    prompt: str = PROMPT
    rounds: int = 5
    context: int = WINDOW
    compact_at: int = COMPACT


def configure_transport():
    transport.TOOLS = TOOLS
    transport.PREFIXES = (f"mcp__{NAME}__", f"mcp__{NAME}_", f"mcp__{NAME}")
    transport.PRIVATE_PATTERN = re.compile(rb"fedprocure-score/[0-9]|w16-host-evaluator-canary-d824|private-score-weights.json")


def remove_container(name):
    subprocess.run([DOCKER, "rm", "-f", name], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False, timeout=25)


def sandboxed(name, image, workdir, memory):
    args = sandbox(name, image, workdir, memory)
    index = args.index("benchmark=omnitax-w10")
    args[index] = "benchmark=fedprocure-w16"
    return args


class Workbench:
    def __init__(self, office, gate, image):
        self.office, self.gate, self.image = office, gate, image
        self.log = office.root / "shell.jsonl"

    def __call__(self, params):
        command = params.get("command")
        duration = params.get("timeout_seconds", 45)
        if not isinstance(command, str) or "\0" in command or len(command.encode()) > 120_000:
            return {"exit_status": 2, "output": "Invalid or oversized command", "truncated": False}
        if not isinstance(duration, int) or isinstance(duration, bool) or not 1 <= duration <= 90:
            return {"exit_status": 2, "output": "Use a timeout of 1–90 seconds", "truncated": False}
        n = self.office.state["round"]
        name = f"fedprocure-shell-{secrets.token_hex(8)}"
        command_line = [*sandboxed(name, self.image, "/workspace", "2g"),
                        *bind(self.office.workspace, "/workspace", False),
                        *bind(self.office.archive, "/archive"), *bind(self.gate, "/office"),
                        *bind(ROOT / "public/fedprocure", "/usr/local/bin/fedprocure"),
                        "--entrypoint", "/usr/bin/setpriv", self.image, "--no-new-privs",
                        "/usr/bin/timeout", "--kill-after=3s",
                        str(duration), "/bin/bash", "--noprofile", "--norc", "-s"]
        with TemporaryFile() as script:
            script.write(command.encode())
            script.seek(0)
            process = subprocess.Popen(command_line, stdin=script, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            try:
                result = bounded_output(process, seconds=duration + 5, head_size=126_000, tail_size=14_000)
            finally:
                remove_container(name)
        append(self.log, {"round": n, "arguments": params, "output": result})
        return result


class ToolHandler(StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            identifier = None
            try:
                if len(line) > 260_000:
                    raise ValueError
                call = json.loads(line)
                if "id" not in call:
                    continue
                identifier = call["id"]
                method, args = call.get("method"), call.get("params", {})
                if method == "initialize":
                    result = {"protocolVersion": args.get("protocolVersion", "2025-06-18"),
                              "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": "1.0"}}
                elif method == "tools/list":
                    result = {"tools": [{"name": key, "description": spec[0], "inputSchema": spec[1]}
                                         for key, spec in TOOLS.items()]}
                elif method == "tools/call":
                    if args.get("name") != "shell" or not isinstance(args.get("arguments"), dict):
                        raise ValueError
                    reply = self.server.operation(args["arguments"])
                    result = {"content": [{"type": "text", "text": encode(reply).decode()}],
                              "isError": False}
                elif method == "ping":
                    result = {}
                else:
                    raise ValueError
                answer = {"jsonrpc": "2.0", "id": identifier, "result": result}
            except (OSError, TypeError, ValueError):
                answer = {"jsonrpc": "2.0", "id": identifier,
                          "error": {"code": -32602, "message": "Invalid workbench request"}}
            try:
                self.wfile.write(encode(answer))
            except (BrokenPipeError, ConnectionResetError):
                break


class OfficeHandler(StreamRequestHandler):
    def handle(self):
        try:
            line = self.rfile.readline(1_400_001)
            if len(line) > 1_400_000:
                raise ValueError
            data = self.server.operation(json.loads(line))
        except (ValueError, TypeError, UnicodeError):
            data = {"ok": False, "error": {"code": "request", "message": "Invalid office request"}}
        try:
            self.wfile.write(encode(data))
        except (BrokenPipeError, ConnectionResetError):
            return


@contextmanager
def server(path, handler, operation):
    with ThreadingUnixStreamServer(str(path), handler) as listener:
        listener.operation = operation
        listener.daemon_threads = True
        path.chmod(0o666)
        process = Thread(target=listener.serve_forever, daemon=True)
        process.start()
        try:
            yield
        finally:
            listener.shutdown()
            process.join()


class Client(W10Client):
    def __init__(self, family, executable, catalog, output, sockets, image, *,
                 reuse=False, context=WINDOW, compact_at=COMPACT):
        if reuse:
            self.family, self.executable = family, executable
            self.output, self.sockets, self.image = output, sockets, image
            self.model = transport.ENDPOINTS[family][1]
            self.context, self.compact_at = context, compact_at
            self.home, self.contract = output / "native-home", output / "contract"
            return
        super().__init__(family, executable, catalog, output, sockets, image, context, compact_at)
        if family == "claude":
            path = self.contract / "mcp.json"
            config = load(path)
            config["mcpServers"][NAME] = config["mcpServers"].pop("omnitax")
            save(path, config, mode=0o444)

    def args(self, prior):
        args = [value.replace("omnitax", NAME).replace("OmniTax", "FedProcure")
                for value in super().args(prior)]
        if self.family == "claude":
            first = args.index("--allowedTools")
            end = args.index("--resume") if "--resume" in args else len(args)
            args[first + 1:end] = [f"mcp__{NAME}__shell"]
        else:
            for index in range(len(args) - 1, 0, -1):
                if args[index - 1] == "-c" and any(part in args[index] for part in (
                        ".omit_tools_from", ".enabled_tools", ".tool_timeout_sec",
                        "model_supports_reasoning_summaries")):
                    del args[index - 1:index + 1]
            index = args.index("resume") if "resume" in args else len(args) - 1
            args[index:index] = ["-c", f'mcp_servers.{NAME}.enabled_tools=["shell"]',
                                 "-c", f"mcp_servers.{NAME}.tool_timeout_sec=120"]
        return args

    def env(self, local):
        env = super().env(local)
        if os.environ.get("DOCKER_HOST"):
            env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
        return env

    def docker(self, name, env, entry, *args):
        prefix = sandboxed(name, self.image, "/home/operator", "4g")
        for source, target, readonly in ((self.home, "/home/operator", False),
                                         (self.contract, "/contract", True),
                                         (self.sockets, "/gate", True), (self.executable, "/runner", True)):
            prefix += bind(source, target, readonly)
        for key in env:
            if key != "DOCKER_HOST":
                prefix += ["--env", key]
        return [*prefix, "--entrypoint", "/usr/bin/setpriv", self.image, "--no-new-privs", entry, *args]


def read_events(path):
    if not path.is_file():
        return []
    with path.open("rb") as stream:
        return [json.loads(line) for line in stream]


def run_native(args, *, stub=None, attempts=3, profile=RuntimeProfile()):
    root = system_disk(args.output)
    reuse = args.resume_incomplete
    if not reuse:
        root.mkdir(parents=True, exist_ok=False)
    with (root / "native.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _run_native(args, root, reuse, stub=stub, attempts=attempts, profile=profile)


def _run_native(args, root, reuse, *, stub, attempts, profile):
    configure_transport()
    manifest = profile.verify_case(args.case)
    identity = {"family": args.family, "model": transport.ENDPOINTS[args.family][1], "mode": args.mode,
                "model_context": profile.context, "case_sha256": manifest["case_sha256"],
                "client_sha256": file_digest(args.executable),
                "catalog_sha256": file_digest(args.catalog) if args.catalog else None}
    records = []
    if reuse:
        previous = load(root / "native-receipt.json")
        if previous["complete"] or any(previous.get(key) != value for key, value in identity.items()):
            raise ValueError("Resume requires an incomplete run with the same case, model, client and condition")
        records = read_events(root / "turns.jsonl")
    (root / "native").mkdir(exist_ok=reuse)
    office = profile.office(args.case, root, manifest=manifest)
    for path in (office.workspace, office.workspace / "notes"):
        os.chown(path, UID, UID)
    gate_key = "" if stub else os.environ[KEYS[args.family]]
    gateway = transport.Gateway(args.family, root, lambda: office.state["round"],
                                key=gate_key, stub=stub,
                                reasoning_effort="high" if args.family == "codex" else None)
    if reuse:
        ids = [row["id"] for row in read_events(gateway.log_path)]
        ids.extend(int(path.name.split(".", 1)[0]) for path in gateway.archives.glob("[0-9]*.gz"))
        gateway.counter = max(ids, default=0)
        if office.state["phase"] == "filed":
            office.open_next()
    first_round = office.state["round"]
    with TemporaryDirectory(prefix="w16-") as directory, ExitStack() as stack:
        sockets = Path(directory)
        workbench_socket, client_socket = sockets / "office", sockets / "client"
        workbench_socket.mkdir(mode=0o755)
        client_socket.mkdir(mode=0o755)
        stack.enter_context(server(workbench_socket / "fedprocure.sock", OfficeHandler, office.handle))
        stack.enter_context(server(client_socket / "tools.sock", ToolHandler, Workbench(office, workbench_socket, args.image)))
        stack.enter_context(transport.serve(client_socket / "model.sock", gateway))
        (client_socket / "model.sock").chmod(0o666)
        client = Client(args.family, args.executable, args.catalog, root, client_socket, args.image,
                        reuse=reuse, context=profile.context, compact_at=profile.compact_at)
        client.isolation(gateway.local)
        session = next((item["session"] for item in reversed(records) if item["session"]), None)
        for n in range(first_round, profile.rounds + 1):
            prior = [item for item in records if item["round"] == n]
            if args.mode == "reset":
                session = next((item["session"] for item in reversed(prior) if item["session"]), None)
            offset = max((item["attempt"] for item in prior), default=0)
            for attempt in range(offset + 1, offset + attempts + 1):
                prompt = profile.prompt.format(round_id=n)
                if attempt > 1:
                    prompt = f"R{n} is still open. Continue your analysis and record the current filing with fedprocure."
                rc, session = client.invoke(prompt, f"r{n}-{attempt}", gateway.local, session, args.timeout)
                record = {"round": n, "attempt": attempt, "session": session, "exit": rc,
                          "filed": f"R{n}" in office.state["receipts"]}
                records.append(record)
                append(root / "turns.jsonl", record)
                if record["filed"]:
                    break
            if office.state["phase"] == "open":
                break
            if n < profile.rounds:
                office.open_next()
    result = {**identity,
              "complete": office.state["phase"] == "complete",
              "rounds": sorted(office.state["receipts"], key=lambda key: int(key[1:])),
              "sessions": [item["session"] for item in records if item["session"]]}
    save(root / "native-receipt.json", result, mode=0o600)
    save(root / "score.json", profile.score(args.case, root), mode=0o600)
    return result


def options():
    p = ArgumentParser()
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
    admit(args)
    if not os.getenv(KEYS[args.family]):
        parser.error(f"The trusted controller requires {KEYS[args.family]}")
    result = run_native(args)
    print(f"{result['family']} {result['mode']}, {len(result['rounds'])}/5 filed")
    return 0 if result["complete"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
