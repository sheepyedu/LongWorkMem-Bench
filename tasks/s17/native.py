"""Native clients in a read-only Docker seat, behind clock-bound Unix sockets."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socketserver
import subprocess
from tempfile import TemporaryDirectory
import threading
import time

from .desk import append
from .gateway import ENDPOINTS, Gateway, Handler, serve
from .protocol import TOOLS, TOOLS_EDITION
from .replay import read_rows, replay
from .scenario import EDITION, PUBLIC_SEED, WINDOWS, digest, wire
from .scoring import SCORING_EDITION
from .seat_client import PORT

CODE = Path(__file__).resolve().parent
MANUAL = CODE / "material" / "SEAT.md"
ACCESS_GUIDE = CODE / "material" / "SEAT_ACCESS.md"
SEAT_IMAGE = "python:3.12-slim"
REFEREE_IMAGE = "lwmb-s17-referee:1"
CONTEXT = 120_000
COMPACT = 98_000
PYTHON = "/usr/local/bin/python3"
DOCKER = shutil.which("docker") or "docker"
SEAT_UID = "65534:65534"
REFEREE_UID = "65533:65533"


def path_on_system_disk(value):
    path = Path(value).resolve()
    if "mount-data" in path.parts or path.parts[:2] == ("/", "mnt"):
        raise ValueError("S17 artifacts and runtime files must use the server system disk.")
    return path


def bind(local, target, *, readonly=True):
    return ["--mount", f"type=bind,source={local},target={target}" + (",readonly" if readonly else "")]


def native_command(*, name, user, workdir, tmp=True):
    call = [DOCKER, "run", "--rm", "-i", "--network", "none", "--read-only", "--user", user,
            "--pids-limit", "512", "--name", name, "--label", "benchmark=s17-metroflow"]
    if tmp:
        call += ["--tmpfs", "/tmp:rw,exec,nosuid,nodev,mode=1777,size=384m"]
    if workdir:
        call += ["--workdir", workdir]
    return call


class Referee:
    def __init__(self, root, vault, seed, *, restore=False):
        self.root = root
        self.vault = vault
        self.seed = seed
        self.restore = restore
        self.lock = threading.Lock()
        self.name = f"s17-ref-{secrets.token_hex(6)}"

    def __enter__(self):
        directory = self.root / "referee"
        directory.mkdir(exist_ok=True, mode=0o700)
        os.chown(directory, 65533, 65533)
        journal = directory / "calls.jsonl"
        command = native_command(name=self.name, user=REFEREE_UID, workdir=None, tmp=False)
        command += bind(directory, "/private", readonly=False) + bind(self.vault, "/archive.sqlite")
        command += [REFEREE_IMAGE, "--vault", "/archive.sqlite", "--journal", "/private/calls.jsonl",
                    "--seed", str(self.seed)]
        if self.restore and journal.exists():
            command.append("--restore")
        self.errors = (self.root / "referee.stderr").open("ab")
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors,
                                        text=True, encoding="utf-8")
        return self

    def call(self, op, **args):
        with self.lock:
            self.process.stdin.write(wire({"op": op, **args}) + "\n")
            self.process.stdin.flush()
            response = self.process.stdout.readline()
        if not response:
            raise RuntimeError("The isolated referee stopped. Inspect referee.stderr.")
        value = json.loads(response)
        if "internal_error" in value:
            raise RuntimeError(value["internal_error"])
        return value

    def __exit__(self, *args):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            subprocess.run([DOCKER, "rm", "-f", self.name], stdout=subprocess.DEVNULL, check=False)
            self.process.wait(timeout=10)
        self.process.stdout.close()
        self.errors.close()


class DeskHandler(socketserver.StreamRequestHandler):
    def handle(self):
        request = json.loads(self.rfile.readline(2_100_000))
        ident = request.get("id")
        method = request.get("method")
        response = {"id": ident, "jsonrpc": "2.0"}
        if method == "initialize":
            result = {"protocolVersion": request["params"]["protocolVersion"],
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "metroflow", "version": TOOLS_EDITION}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            params = request.get("params", {})
            label = params.get("name")
            if not isinstance(label, str) or label not in TOOLS:
                value = {"status": "error", "code": "unknown_tool", "message": "Use a published seat tool."}
            else:
                value = self.server.referee.call("call", name=label, args=params.get("arguments", {}),
                                                 window=request.get("_bound_window", -1))
            result = {"content": [{"type": "text", "text": wire(value)}], "isError": value["status"] == "error"}
        else:
            response["error"] = {"code": -32601, "message": "This capability is not available."}
            result = None
        if result is not None:
            response["result"] = result
        self.wfile.write((wire(response) + "\n").encode())


def stage_catalog(path):
    raw = json.loads(path.read_bytes())
    card = [card for card in raw["models"] if card.get("slug") == ENDPOINTS["codex"][1]]
    if len(card) != 1:
        raise ValueError("The catalog must have one GPT-6.1 Terra card.")
    return {"models": [{**card[0], "context_window": CONTEXT, "max_context_window": CONTEXT, "tool_mode": "direct",
                       "supports_search_tool": False, "use_responses_lite": False}]}


class Client:
    def __init__(self, family, root, sockets, binary, catalog):
        self.family = family
        self.model = ENDPOINTS[family][1]
        self.root = root
        self.sockets = sockets
        self.binary = binary
        self.home, self.work, self.contract = [root / name for name in ("home", "work", "contract")]
        for path in (self.home, self.work, self.home / ".codex"):
            path.mkdir(exist_ok=True, mode=0o700)
            os.chown(path, 65534, 65534)
        self.contract.mkdir(exist_ok=True, mode=0o755)
        self.contract.chmod(0o755)
        shutil.copyfile(CODE / "seat_client.py", self.contract / "seat_client.py")
        shutil.copyfile(MANUAL, self.contract / "SEAT.md")
        shutil.copyfile(ACCESS_GUIDE, self.contract / "SEAT_ACCESS.md")
        if family == "codex":
            (self.contract / "catalog.json").write_text(wire(stage_catalog(catalog)), encoding="utf-8")
        for path in self.contract.iterdir():
            path.chmod(0o644)

    def mounts(self, name, *, env=None):
        command = native_command(name=name, user=SEAT_UID, workdir="/work")
        command += bind(self.home, "/home/player", readonly=False) + bind(self.work, "/work", readonly=False)
        command += bind(self.contract, "/contract") + bind(self.sockets, "/gate") + bind(self.binary, "/runner")
        for key in env or ():
            command += ["--env", key]
        return command

    def isolation_check(self):
        script = (
            "import ctypes,os,socket;"
            "assert ctypes.CDLL(None).prctl(38,1,0,0,0)==0;"
            "assert os.getuid()==65534 and socket.if_nameindex()==[(1,'lo')];"
            "assert not any(os.path.exists(p) for p in ['/app/tasks/s17','/archive.sqlite','/private','/root/orca']);"
            "assert sorted(os.listdir('/gate'))==['provider.sock','tools.sock'];"
            "assert 'ARK_API_KEY' not in os.environ and 'OPENAI_API_KEY' not in os.environ;"
            "d=dict(line.split(':',1) for line in open('/proc/self/status') if ':' in line);"
            "assert d['NoNewPrivs'].strip()=='1' and int(d['CapEff'],16)==int(d['CapPrm'],16)==0;"
            "assert not os.access('/contract/SEAT.md',os.W_OK); print('isolated')"
        )
        name = f"s17-check-{secrets.token_hex(6)}"
        reply = subprocess.check_output([*self.mounts(name), "--entrypoint", PYTHON, SEAT_IMAGE, "-c", script],
                                        timeout=40, text=True)
        return reply.strip() == "isolated"

    def environment(self, token):
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/home/player", "USER": "player",
               "LANG": "C.UTF-8", "TMPDIR": "/tmp", "CI": "true", "TOKIO_WORKER_THREADS": "4",
               "RAYON_NUM_THREADS": "4"}
        if self.family == "codex":
            return {**env, "OPENAI_API_KEY": token, "CODEX_HOME": "/home/player/.codex"}
        return {**env, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{PORT}", "ANTHROPIC_AUTH_TOKEN": token,
                "ANTHROPIC_MODEL": self.model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": self.model,
                "ANTHROPIC_DEFAULT_SONNET_MODEL": self.model, "ANTHROPIC_DEFAULT_OPUS_MODEL": self.model,
                "CLAUDE_CODE_AUTO_COMPACT_WINDOW": str(CONTEXT),
                "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": str(round(COMPACT * 100 / CONTEXT)),
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
                "ENABLE_TOOL_SEARCH": "false", "MCP_TOOL_TIMEOUT": "120000", "API_TIMEOUT_MS": "350000"}

    def args(self, window, session):
        mcp_args = ["/contract/seat_client.py", "mcp", str(window)]
        if self.family == "claude":
            config = {"mcpServers": {"metroflow": {"command": PYTHON, "args": mcp_args}}}
            return ["/runner", "--bare", "-p", "--verbose", "--output-format", "stream-json", "--model", self.model,
                    "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--mcp-config", wire(config),
                    "--permission-mode", "dontAsk", "--disable-slash-commands",
                    "--allowedTools", ",".join(f"mcp__metroflow__{tool}" for tool in TOOLS),
                    *(("--resume", session) if session else ())]
        launch = ["/runner", "exec", "--json", "--skip-git-repo-check", "--sandbox", "read-only", "-m", self.model]
        for feature in ("shell_tool", "unified_exec", "goals", "multi_agent", "apps", "code_mode_host", "code_mode",
                        "code_mode_only", "incremental_tools", "incremental_tools_legacy", "mcp_lazy_stdio_startup",
                        "deferred_tool_world_state", "incremental_exec_tools"):
            launch += ["--disable", feature]
        config = {
            "model_reasoning_effort": "high", "approval_policy": "never", "web_search": "disabled",
            "model_provider": "metroflow", "model_providers.metroflow.name": "MetroFlow local relay",
            "model_providers.metroflow.base_url": f"http://127.0.0.1:{PORT}/v1",
            "model_providers.metroflow.env_key": "OPENAI_API_KEY", "model_providers.metroflow.wire_api": "responses",
            "model_providers.metroflow.request_max_retries": 2, "model_providers.metroflow.stream_max_retries": 2,
            "model_catalog_json": "/contract/catalog.json",
            "model_reasoning_summary": "auto", "model_context_window": CONTEXT,
            "model_auto_compact_token_limit": COMPACT, "mcp_servers.metroflow.command": PYTHON,
            "mcp_servers.metroflow.args": mcp_args, "mcp_servers.metroflow.cwd": "/work",
            "mcp_servers.metroflow.required": True, "mcp_servers.metroflow.default_tools_approval_mode": "approve",
            "mcp_servers.metroflow.tool_timeout_sec": 120, "mcp_servers.metroflow.enabled_tools": list(TOOLS),
        }
        for key, value in config.items():
            launch += ["-c", f"{key}={wire(value)}"]
        return [*launch, "resume", session, "-"] if session else [*launch, "-"]

    def invoke(self, prompt, window, attempt, session, token):
        stem = f"W{window:03}-A{attempt}"
        name = f"s17-{self.family}-{secrets.token_hex(5)}-{stem.lower()}"
        env = self.environment(token)
        command = [*self.mounts(name, env=env), "--entrypoint", PYTHON, SEAT_IMAGE,
                   "/contract/seat_client.py", *self.args(window, session)]
        base = self.root / "native" / stem
        base.with_suffix(".prompt").write_text(prompt, encoding="utf-8")
        with base.with_suffix(".jsonl").open("xb") as output, base.with_suffix(".stderr").open("xb") as errors:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=errors,
                                     env={**env, **{key: os.environ[key] for key in ("DOCKER_HOST", "DOCKER_CONTEXT")
                                                     if key in os.environ}}, start_new_session=True)
            try:
                child.communicate(prompt.encode(), timeout=2700)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=10)
                subprocess.run([DOCKER, "rm", "-f", name], stdout=subprocess.DEVNULL, check=False)
        detected = identity(base.with_suffix(".jsonl"))
        if detected and session and detected != session:
            raise ValueError("The client switched its native session during the campaign.")
        return child.returncode, detected or session


def identity(path):
    for line in path.read_bytes().splitlines():
        try:
            item = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if not isinstance(item, dict):
            continue
        if item.get("type") == "thread.started" and item.get("thread_id"):
            return item["thread_id"]
        if item.get("session_id"):
            return item["session_id"]
    return None


def optional_rows(path):
    return list(read_rows(path)) if path.exists() else []


def run(family, directory, binary, vault, *, catalog=None, seed=PUBLIC_SEED, key="", fixture=None,
        resume=False, admission=None):
    root, binary, vault = map(path_on_system_disk, (directory, binary, vault))
    catalog = path_on_system_disk(catalog) if catalog else None
    if not fixture and not key:
        raise ValueError("Provider credential is required for a live campaign.")
    target = 2 if fixture else WINDOWS
    if resume:
        if (root / "completed.json").exists():
            raise ValueError("This campaign already finished.")
    else:
        root.mkdir(parents=True, mode=0o700)
    (root / "native").mkdir(exist_ok=True)
    selected = ENDPOINTS[family]
    version = subprocess.check_output([str(binary), "--version"], env={"PATH": "/usr/bin:/bin", "HOME": str(root)},
                                      text=True, timeout=20).strip()
    manifest = {"edition": EDITION, "tools_edition": TOOLS_EDITION, "scoring_edition": SCORING_EDITION,
                "seed": seed, "model": selected[1], "route": selected[0],
                "reasoning": "high" if family == "codex" else "direct",
                "fixture": bool(fixture), "client_version": version, "windows": target, "admission": admission,
                "context_window": CONTEXT, "native_compact_threshold": COMPACT}
    manifest_path = root / "manifest.json"
    if resume and json.loads(manifest_path.read_bytes()) != manifest:
        raise ValueError("Resume must use the same admitted instance and model configuration.")
    manifest_path.write_text(wire(manifest), encoding="utf-8")
    log_path = root / "turns.jsonl"
    attempts = optional_rows(log_path)
    identities = {x["session"] for x in attempts if x.get("session")}
    identities.update(found for path in (root / "native").glob("*.jsonl") if (found := identity(path)))
    if len(identities) > 1:
        raise ValueError("One campaign requires one native session.")
    session = next(iter(identities), None)

    with ExitStack() as context:
        referee = context.enter_context(Referee(root, vault, seed, restore=resume))
        sockets = Path(context.enter_context(TemporaryDirectory(prefix="mf17-", dir="/tmp")))
        sockets.chmod(0o755)
        current = referee.call("status")
        window = current["window"]
        initial = max((int(p.name.split(".")[0]) for p in (root / "wire").glob("*.gz")), default=0)
        gateway = Gateway(family, root, lambda: window, key, fixture=fixture, initial=initial)
        context.enter_context(serve(sockets / "tools.sock", DeskHandler, referee=referee))
        context.enter_context(serve(sockets / "provider.sock", Handler, gateway=gateway))
        client = Client(family, root, sockets, binary, catalog)
        if not client.isolation_check():
            raise RuntimeError("The participant isolation probe failed.")
        (root / "isolation.json").write_text(wire({"network": "none", "interfaces": ["lo"], "readonly_root": True,
                                                 "seat_uid": 65534, "referee_uid": 65533, "no_new_privs": True,
                                                 "seat_effective_caps": 0, "seat_permitted_caps": 0,
                                                 "seat_mounts": ["contract", "native-session", "work", "binary",
                                                                 "tools.sock", "provider.sock"]}), encoding="utf-8")
        while not (current["closed"] and current["window"] >= target):
            if current["closed"]:
                packet = referee.call("open")
            else:
                packet = referee.call("packet")
            window = packet["board"]["window"]
            label = f"Week {packet['board']['week']:02} {packet['board']['phase']}"
            first = not session
            base_prompt = (MANUAL.read_text() + "\n\n" + ACCESS_GUIDE.read_text() + "\n\n" if first else "") + (
                f"Operate {label}, window {window} of {WINDOWS}. Read the released files and use the MetroFlow "
                "tools to run the railway. Write notes before committing. An accepted commit_window closes this window. "
                "Yield after the accepted response.\n\n" + wire(packet)
            )
            known = [x["attempt"] for x in attempts if x["window"] == window]
            attempt0 = max(known, default=0) + 1
            for attempt in range(attempt0, attempt0 + 4):
                append(log_path, {"window": window, "label": label, "event": "start", "attempt": attempt,
                                  "session": session, "unix_time": round(time.time(), 3)})
                prompt = base_prompt if attempt == attempt0 or not session else (
                    f"{label} is still open. Continue from the board, correct any rejected operations, "
                    "and seal the current window before ending the turn."
                )
                code, session = client.invoke(prompt, window, attempt, session, gateway.local)
                current = referee.call("status")
                append(log_path, {"window": window, "label": label, "event": "exit", "attempt": attempt,
                                  "session": session, "exit_code": code, "sealed": current["closed"],
                                  "journal_sha256": current["head"], "unix_time": round(time.time(), 3)})
                if current["closed"] and session:
                    print(f"{family}: sealed window {window:03}/{target}", flush=True)
                    break
                recent = [x for x in optional_rows(root / "provider.jsonl") if x["window"] == window and x["upstream"]]
                if recent and recent[-1]["status"] in (401, 402, 403, 404):
                    raise RuntimeError(f"{family} provider HTTP {recent[-1]['status']} in window {window}.")
            if not current["closed"] or not session:
                raise RuntimeError(f"Unsealed native window {window}. Resume with the same admission.")
        result = referee.call("grade")

    reproduced = replay(root / "referee" / "calls.jsonl", seed=seed, vault=vault)
    try:
        if result != reproduced.finished():
            raise RuntimeError("Independent offline replay differs from the isolated referee.")
    finally:
        reproduced.vault.close()
    report = {"family": family, "session": session, "windows": target, "grade": result,
              "offered_requests": gateway.count, "independent_replay_equal": True, "fixture": bool(fixture)}
    temp = root / "completed.tmp"
    temp.write_text(wire(report), encoding="utf-8")
    temp.replace(root / "completed.json")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=ENDPOINTS)
    parser.add_argument("output", type=Path)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--admission", type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.family == "codex" and args.catalog is None:
        parser.error("Codex needs a Terra model catalog.")
    if args.admission is None:
        parser.error("Run both native fixtures and the offline admission before using a provider.")
    from .acceptance import verify
    frozen = verify(args.admission, args.family, args.binary, args.vault, args.catalog)
    key = os.environ.get(ENDPOINTS[args.family][2], "")
    print(wire(run(args.family, args.output, args.binary, args.vault, catalog=args.catalog,
                   key=key, resume=args.resume, admission=frozen)))


if __name__ == "__main__":
    main()
