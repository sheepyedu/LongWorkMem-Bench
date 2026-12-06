"""Isolated native Codex/Claude Code seats for the same public C14 interface."""

from argparse import ArgumentParser
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread

from tasks.w10 import gateway as transport
from tasks.w10.native import Client as NativeClient, bounded_output
from tasks.w10.session import append, now

from .common import ROOT, load, sha_file, wire, write_json
from .controller import Office, Server
from .edition import matches_seal
from .engine import DOCKER, IMAGE, USER_ID, Worker, base_container, mount, name_for, remove_container, system_disk


NAMESPACE = "siliconeco"
ENV_KEY = {"codex": "OPENAI_API_KEY", "claude": "ARK_API_KEY"}
ROUND_WINDOW = 400_000
COMPACT_AT = 352_000
TOOLS = {"shell": (
    "Run a shell command as the engineer in /workspace. The released archive is read-only. "
    "Use eco-cli for EDA operations and stage submissions. Set timeout_seconds to 590 for "
    "synthesis and submissions so placement or a clean build can finish.",
    {"type": "object",
     "properties": {"command": {"type": "string"}, "timeout_seconds": {"type": "integer", "minimum": 1,
                                                                      "maximum": 590}},
     "required": ["command"], "additionalProperties": False},
)}
PROMPT = (
    "You are handling release R{n} of the Helios-M3 controller. Use the shell tool to "
    "read /archive/releases/R1/TASK_CONTRACT.md and /archive/releases/R{n}/stage.md. "
    "Use /archive/releases/R{n}/delta_manifest.json to locate the release evidence. "
    "The editable design is /workspace/submission and historical records are in "
    "/archive/releases. Investigate, edit and check the real RTL. Submit this release "
    "through eco-cli when ready, using submit-final for R6. Stop the turn after you receive the receipt."
)


def configure_transport():
    import re
    transport.TOOLS = TOOLS
    transport.PREFIXES = (f"mcp__{NAMESPACE}__", f"mcp__{NAMESPACE}_", f"mcp__{NAMESPACE}")
    transport.PRIVATE_PATTERN = re.compile(
        rb"siliconeco-score/|reference-solution-c14|skill-siliconeco-verifier-canary-225e"
    )


class Shell:
    def __init__(self, office, gate, image):
        self.office = office
        self.gate = gate
        self.image = image
        self.log = office.root / "shell.jsonl"
        self.bin = office.root / "seat-tools"
        self.bin.mkdir(exist_ok=True)
        cli = self.bin / "eco-cli"
        shutil.copyfile(ROOT / "public" / "eco-cli", cli)
        cli.chmod(0o755)

    def __call__(self, args):
        command = args.get("command")
        if not isinstance(command, str) or len(command.encode()) > 125_000 or "\0" in command:
            return {"exit_status": 2, "output": "Invalid or oversized command", "truncated": False}
        timeout = args.get("timeout_seconds", 80)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 590:
            return {"exit_status": 2, "output": "Use a timeout of 1–590 seconds", "truncated": False}
        name = name_for("shell", str(self.office.root) + secrets.token_hex(8))
        cmd = [
            *base_container(name, self.image), "-i", "--workdir", "/workspace",
            *mount(self.office.workspace, "/workspace", write=True),
            *mount(self.office.archive, "/archive/releases"),
            *mount(self.bin / "eco-cli", "/usr/local/bin/eco-cli"),
            *mount(self.gate, "/gate"),
            self.image, "setpriv", "--no-new-privs", "timeout", "--kill-after=3s",
            str(max(timeout - 1, 1)), "/bin/bash", "--noprofile", "--norc", "-s",
        ]
        start = {"at": now(), "round": self.office.state["round"], "arguments": args}
        with TemporaryFile() as script:
            script.write(command.encode())
            script.seek(0)
            process = subprocess.Popen(cmd, stdin=script, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            try:
                result = bounded_output(process, seconds=timeout + 4, head_size=42_000, tail_size=10_000)
            finally:
                remove_container(name)
        append(self.log, {**start, "output": result, "completed": now()})
        return result


class ToolsHandler(StreamRequestHandler):
    def handle(self):
        shell = self.server.shell
        for line in self.rfile:
            try:
                if len(line) > 262_144:
                    raise ValueError
                packet = json.loads(line)
                if "id" not in packet:
                    continue
                method = packet.get("method")
                if method == "initialize":
                    version = packet.get("params", {}).get("protocolVersion", "2025-06-18")
                    data = {"protocolVersion": version, "capabilities": {"tools": {}},
                            "serverInfo": {"name": "siliconeco", "version": "1.0"}}
                elif method == "tools/list":
                    data = {"tools": [{"name": n, "description": d, "inputSchema": s}
                                      for n, (d, s) in TOOLS.items()]}
                elif method == "tools/call":
                    req = packet.get("params", {})
                    if req.get("name") != "shell" or not isinstance(req.get("arguments"), dict):
                        raise ValueError
                    result = shell(req["arguments"])
                    body = wire(result).decode()
                    data = {"content": [{"type": "text", "text": body}], "isError": False}
                elif method == "ping":
                    data = {}
                else:
                    data = []
                response = {"jsonrpc": "2.0", "id": packet["id"], "result": data}
            except (OSError, TypeError, ValueError):
                response = {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32602, "message": "Invalid or unavailable engineer tool call"}}
            try:
                self.wfile.write(wire(response))
            except (BrokenPipeError, ConnectionResetError):
                break


@contextmanager
def serve_tools(path, shell):
    with ThreadingUnixStreamServer(str(path), ToolsHandler) as server:
        server.daemon_threads = True
        server.shell = shell
        path.chmod(0o666)
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            yield
        finally:
            server.shutdown()
            t.join()


@contextmanager
def serve_office(path, office):
    with Server(path, office) as server:
        t = Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            yield
        finally:
            server.shutdown()
            t.join()


class Client(NativeClient):
    def __init__(self, family, executable, catalog, output, sockets, image):
        super().__init__(family, executable, catalog, output, sockets, image, ROUND_WINDOW, COMPACT_AT)
        if family == "claude":
            path = self.contract / "mcp.json"
            data = load(path)
            path.chmod(0o644)
            data["mcpServers"][NAMESPACE] = data["mcpServers"].pop("omnitax")
            data["mcpServers"][NAMESPACE]["command"] = "/usr/bin/python3"
            path.write_bytes(wire(data))
            path.chmod(0o444)

    def args(self, prior):
        args = [arg.replace("omnitax", NAMESPACE).replace("OmniTax", "SiliconECO")
                .replace("/usr/local/bin/python3", "/usr/bin/python3")
                for arg in super().args(prior)]
        if self.family == "codex":
            for i in range(len(args) - 1, 0, -1):
                if args[i - 1] == "-c" and (
                    ".omit_tools_from" in args[i] or ".enabled_tools" in args[i] or
                    ".tool_timeout_sec" in args[i] or "model_supports_reasoning_summaries" in args[i]
                ):
                    del args[i - 1:i + 1]
            idx = args.index("resume") if "resume" in args else len(args) - 1
            args[idx:idx] = ["-c", f"mcp_servers.{NAMESPACE}.enabled_tools=[\"shell\"]",
                            "-c", f"mcp_servers.{NAMESPACE}.tool_timeout_sec=610"]
        else:
            idx = args.index("--allowedTools")
            end = args.index("--resume") if "--resume" in args else len(args)
            args[idx + 1:end] = [f"mcp__{NAMESPACE}__shell"]
        return args

    def environment(self, local):
        env = super().env(local)
        env.update(HOME="/home/engineer")
        if self.family == "codex":
            env["CODEX_HOME"] = "/home/engineer/.codex"
        else:
            env["MCP_TOOL_TIMEOUT"] = "610000"
        if os.getenv("DOCKER_HOST"):
            env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
        return env

    def invocation(self, name, args, environ):
        command = [*base_container(name, self.image, memory="4g"), "-i", "--workdir", "/workspace",
                   *mount(self.home, "/home/engineer", write=True),
                   *mount(self.contract, "/contract"), *mount(self.sockets, "/gate"),
                   *mount(self.executable, "/runner")]
        for key in sorted(set(environ) - {"DOCKER_HOST"}):
            command.extend(("--env", key))
        return command + [self.image, "setpriv", "--no-new-privs",
                          "python3", "/contract/relay.py", *args]

    def turn(self, message, stem, local, session):
        env = self.environment(local)
        name = name_for(stem, self.output)
        cmd = self.invocation(name, self.args(session), env)
        out = self.output / "native" / (stem + ".jsonl")
        err = out.with_suffix(".stderr")
        with out.open("xb") as stdout, err.open("xb") as stderr:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
                                    env=env, start_new_session=True)
            try:
                proc.communicate(message.encode(), timeout=4100)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            finally:
                remove_container(name)
        with out.open("rb") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeError):
                    continue
                if event.get("type") == "thread.started" and event.get("thread_id"):
                    session = event["thread_id"]
                    break
                if event.get("session_id"):
                    session = event["session_id"]
                    break
        return proc.returncode, session


def own_workspace(root):
    for path in (root, *root.rglob("*")):
        if not path.is_symlink():
            os.chown(path, USER_ID, USER_ID)


def run_native(args, *, stub=None, rounds=6, attempts=3):
    # The project and output paths may exceed the AF_UNIX address limit.
    with TemporaryDirectory(prefix="c14-", dir=system_disk("/tmp")) as sockets:
        return _run_native(args, Path(sockets), stub=stub, rounds=rounds, attempts=attempts)


def _run_native(args, sockets, *, stub, rounds, attempts):
    configure_transport()
    root = system_disk(args.output)
    root.mkdir(parents=True, exist_ok=False)
    (root / "native").mkdir()
    engine = Worker(args.case, args.pdk, root, args.image)
    office = Office(args.case, root, engine)
    seat, host = sockets / "seat-gate", sockets / "host-gate"
    seat.mkdir(mode=0o755)
    host.mkdir(mode=0o755)
    client = Client(args.family, args.executable, args.catalog, root, host, args.image)
    own_workspace(office.workspace)
    own_workspace(client.home)
    chosen_key = "" if stub else os.environ[ENV_KEY[args.family]]
    model = transport.Gateway(args.family, root, lambda: office.state["round"], key=chosen_key,
                              reasoning_effort="high" if args.family == "codex" else None, stub=stub)
    session = None
    with ExitStack() as stack:
        stack.enter_context(transport.serve(host / "model.sock", model))
        (host / "model.sock").chmod(0o666)
        stack.enter_context(serve_tools(host / "tools.sock", Shell(office, seat, args.image)))
        stack.enter_context(serve_office(seat / "eco.sock", office))
        for n in range(1, rounds + 1):
            if args.mode == "reset":
                session = None
            for attempt in range(1, attempts + 1):
                stem = f"r{n}-{attempt}"
                message = PROMPT.format(n=n)
                if attempt > 1:
                    message = f"Release R{n} remains open. Continue the engineering work and record the stage through eco-cli."
                rc, session = client.turn(message, stem, model.local, session)
                append(root / "turns.jsonl", {"round": n, "attempt": attempt, "exit": rc,
                                              "session": session, "state": office.state["phase"],
                                              "receipt": f"R{n}" in office.state["receipts"]})
                if f"R{n}" in office.state["receipts"]:
                    break
                if not session:
                    raise RuntimeError(f"The native client returned no session for R{n}")
            if f"R{n}" not in office.state["receipts"]:
                break
    write_json(root / "native-receipt.json", {"rounds": sorted(office.state["receipts"]),
               "complete": office.state["phase"] == "recorded", "family": args.family,
               "client_sha256": sha_file(args.executable), "mode": args.mode})
    return office.state


def parser():
    p = ArgumentParser()
    p.add_argument("family", choices=tuple(ENV_KEY))
    p.add_argument("output", type=Path)
    p.add_argument("--executable", type=Path, required=True)
    p.add_argument("--catalog", type=Path)
    p.add_argument("--case", type=Path, required=True)
    p.add_argument("--pdk", type=Path, required=True)
    p.add_argument("--image", default=IMAGE)
    p.add_argument("--mode", choices=("continuous", "reset"), default="continuous")
    p.add_argument("--seal", type=Path, required=True)
    return p


def main():
    p = parser()
    a = p.parse_args()
    seal = load(a.seal)
    if not matches_seal(a.case, a.pdk, a.image, seal):
        p.error("A matching offline acceptance seal is required")
    if a.family == "codex" and not a.catalog:
        p.error("Codex uses a locked Terra model catalogue")
    observed_client = {"client_sha256": sha_file(a.executable),
                       "catalog_sha256": sha_file(a.catalog) if a.catalog else None}
    if observed_client != seal.get("clients", {}).get(a.family):
        p.error("The client and model catalogue must match the offline fixture validation")
    if not os.getenv(ENV_KEY[a.family]):
        p.error(f"Export {ENV_KEY[a.family]} for the trusted controller")
    run_native(a)


if __name__ == "__main__":
    main()
