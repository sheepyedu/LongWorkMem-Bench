"""Run the native coding clients against one staged workstation and private provider relays."""

import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep, time
from urllib.parse import urlparse
from uuid import uuid4

from tasks.c13.host.provider_relay import Relay
from tasks.w1.gateway import Gateway
from tasks.w3.native import codec_catalog
from tasks.c15 import MATERIAL, SCORER
from tasks.protocol import C15_INTERFACE
from .desk import Desk, Socket
from .publication import publish
from .records import load_bank
from .runtime import PRIVILEGES, bind, docker_command, kill, read_json, save

LOCAL_PORT = 46118
MODEL = {"codex": "gpt-6.1-terra", "claude": "deepseek-v4-1-flash-261017"}
KEY = {"codex": "OPENAI_API_KEY", "claude": "ARK_API_KEY"}
CLAUDE_TOOLS = frozenset(("Bash", "Read", "Write", "Edit", "MultiEdit", "Grep", "Glob", "TodoWrite", "TaskCreate",
                          "TaskUpdate", "TaskGet", "TaskList", "NotebookEdit"))
ROOT = Path(__file__).resolve().parents[1]
SESSION = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")


def protected(bank, raw, secret):
    if any(marker in raw for marker in (SCORER.encode(), b"c15-private-freeze", secret.encode())):
        raise ValueError("Private evaluation material in provider request")
    # Individual test identities are private. Public diagnoses, SI units and
    # work order IDs can appear in tool output without triggering this guard.
    hidden = getattr(bank, "private_id_markers", ())
    if any(marker in raw for marker in hidden):
        raise ValueError("Private case identity in provider request")


class MeasuredRelay(Relay):
    def __init__(self, path, trace, desk, secret, fixture=None):
        self.desk = desk
        self.guard_secret = secret
        actual = None if fixture is not None else secret
        super().__init__(path, trace, secret=actual, fixture=fixture,
                         stage=lambda: {"release": desk.active_stage}, effort="high")

    def check(self, request, path):
        super().check(request, path)
        protected(self.desk, json.dumps(request, ensure_ascii=False).encode(), self.guard_secret)


@contextmanager
def service(server):
    thread = Thread(target=server.serve_forever, name="benchmark-bridge", daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def session_from(family, file):
    found = None
    with file.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            candidate = record.get("thread_id") if family == "codex" else record.get("session_id")
            if isinstance(candidate, str) and SESSION.fullmatch(candidate):
                found = candidate
    return found


def instruction(stage, retry=False):
    after = ("Seal R6 and submit-final. Stop after the final receipt." if stage == 6 else
             f"Seal R{stage}, then finish this turn. Continue the next work order when it is assigned.")
    recovery = " Inspect your last visible tool errors and proceed with the work already saved." if retry else ""
    return (f"Complete ThermalTwin release R{stage}. Read /workspace/TASK_CONTRACT.md and "
            f"/archive/releases/R{stage}/WORK_ORDER.md. Work in /workspace/submission and use the released archives and the rig. "
            "Use independent checks before making engineering claims. "
            "Keep a handover note and material needed to reproduce your result. "
            + after + recovery)


def native_arguments(family, resume):
    if family == "codex":
        initial = ["/opt/runner", "exec", "--json", "--skip-git-repo-check",
                   "--dangerously-bypass-approvals-and-sandbox", "-m", MODEL[family]]
        for feature in ("multi_agent", "goals", "apps"):
            initial += ["--disable", feature]
        options = {
            "approval_policy": "never", "web_search": "disabled", "model_reasoning_effort": "high",
            "model_provider": "thermal", "model_providers.thermal.name": "ThermalTwin Responses",
            "model_providers.thermal.base_url": f"http://127.0.0.1:{LOCAL_PORT}/v1",
            "model_providers.thermal.env_key": "OPENAI_API_KEY",
            "model_providers.thermal.wire_api": "responses", "model_providers.thermal.request_max_retries": 2,
            "model_providers.thermal.stream_max_retries": 2, "model_catalog_json": "/contract/catalog.json",
            "model_context_window": 180_000, "model_auto_compact_token_limit": 158_000,
            "model_supports_reasoning_summaries": True,
        }
        for key, value in options.items():
            initial += ["-c", key + "=" + json.dumps(value)]
        return initial + (["resume", resume] if resume else []) + ["-"]
    return ["/opt/runner", "--bare", "-p", "--verbose", "--output-format", "stream-json",
            "--model", MODEL[family], "--setting-sources", "", "--strict-mcp-config",
            "--tools", ",".join(sorted(CLAUDE_TOOLS)), "--permission-mode", "bypassPermissions",
            "--dangerously-skip-permissions", *(("--resume", resume) if resume else ())]


def native_environment(family, local):
    shared = {"HOME": "/client", "USER": "operator", "PATH": "/contract/bin:/opt/thermal/venv/bin:/usr/local/bin:/usr/bin:/bin",
              "LANG": "C.UTF-8", "CI": "true", "OPENBLAS_NUM_THREADS": "1",
              "RAYON_NUM_THREADS": "4", "TOKIO_WORKER_THREADS": "4", "CUDA_VISIBLE_DEVICES": "",
              "DISABLE_TELEMETRY": "1"}
    if family == "codex":
        return {**shared, "CODEX_HOME": "/client/.codex", "OPENAI_API_KEY": local}
    model = MODEL[family]
    return {**shared, "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{LOCAL_PORT}",
            "ANTHROPIC_API_KEY": local, "ANTHROPIC_MODEL": model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            "ANTHROPIC_DEFAULT_OPUS_MODEL": model, "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "180000",
            "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "88", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1", "ENABLE_TOOL_SEARCH": "false", "API_TIMEOUT_MS": "420000"}


LAUNCH = """#!/bin/bash
set -eu
socat TCP4-LISTEN:46118,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/gate/provider.sock &
bridge=$!
trap 'kill "$bridge" 2>/dev/null || true' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do
    if python -c 'import socket; s=socket.socket(); s.settimeout(.1); s.connect(("127.0.0.1", 46118))' 2>/dev/null; then break; fi
    sleep .1
done
"$@"
"""


def client_material(path, catalog):
    path.mkdir(exist_ok=True, parents=True, mode=0o755)
    (path / "bin").mkdir(exist_ok=True, mode=0o755)
    shutil.copy2(ROOT / "public/bin/twin-cli", path / "bin/twin-cli")
    (path / "launch").write_text(LAUNCH)
    (path / "launch").chmod(0o755)
    if catalog:
        (path / "catalog.json").write_bytes(codec_catalog(catalog))
        (path / "catalog.json").chmod(0o644)


def run_client(desk, family, client, contract, home, local, output, prompt, resume, *, duration):
    home.mkdir(exist_ok=True, parents=True, mode=0o700)
    os.chown(home, 1000, 1000)
    if family == "codex":
        local_home = home / ".codex"
        local_home.mkdir(mode=0o700, exist_ok=True)
        os.chown(local_home, 1000, 1000)
    name = "tt-live-" + uuid4().hex
    command = docker_command(desk.image, name, temp="6g", memory="9g")
    command[0] = shutil.which(command[0]) or command[0]
    command += ["-i", "--workdir", "/workspace"]
    for source, mount, writable in (
        (desk.workspace, "/workspace", True), (desk.archive, "/archive", False),
        (ROOT / "public/TASK_CONTRACT.md", "/workspace/TASK_CONTRACT.md", False),
        (desk.gate, "/gate", False), (home, "/client", True),
        (contract, "/contract", False), (client, "/opt/runner", False),
    ):
        command += bind(source, mount, writable)
    env = native_environment(family, local)
    for key, value in env.items():
        command += ["--env", f"PATH={value}" if key == "PATH" else key]
    command += ["--entrypoint", PRIVILEGES[0], desk.image, *PRIVILEGES[1:],
                "/contract/launch", *native_arguments(family, resume)]
    with output.open("xb") as journal:
        try:
            completed = subprocess.run(command, input=(prompt + "\n").encode(), stdout=journal, stderr=subprocess.STDOUT,
                                       env={**os.environ, **{key: val for key, val in env.items() if key != "PATH"}},
                                       timeout=duration, check=False)
            return completed.returncode
        except subprocess.TimeoutExpired:
            kill(name)
            return 124


@contextmanager
def provider(desk, family, key, output, *, fixture=None):
    if family == "codex":
        relay = MeasuredRelay(str(desk.gate / "provider.sock"), output / "provider", desk, key, fixture)
        with service(relay):
            yield "isolated-router-session"
        return
    (output / "trace").mkdir(exist_ok=True)
    route = Gateway(key, output, allowed=CLAUDE_TOOLS, private_markers=(key, SCORER),
                    stream_upstream=True, bypass_proxy=True, timeout=420,
                    inspect_body=lambda raw: protected(desk, raw, key))
    if fixture:
        route.opener = fixture
    with route:
        port = urlparse(route.base).port
        sock = desk.gate / "provider.sock"
        proxy = subprocess.Popen(["python3", "-m", "tasks.c13.host.proxy_bridge", str(sock), str(port), "1000"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(80):
                if sock.is_socket():
                    break
                if proxy.poll() is not None:
                    raise RuntimeError("Claude provider bridge process exited")
                sleep(.05)
            else:
                raise TimeoutError("Claude provider bridge did not create its socket")
            yield route.token
        finally:
            proxy.terminate()
            proxy.wait(timeout=10)


def run(bank, output, image, family, client, key, catalog, *, mode="A", fixture=None, wall_time=5400):
    client = Path(client).resolve(strict=True)
    output = Path(output).resolve()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    desk = Desk(output, bank, image)
    desk.defer_release = True
    private = load_bank(bank, "hidden-cases.json")
    desk.private_id_markers = tuple(record.case["case_id"].encode() for record in private)
    contract = output / "public-contract"
    client_material(contract, catalog)
    history = None
    errors = []
    save(output / "environment.json", {"family": family, "model": MODEL[family], "mode": mode, "image": image,
                                       "reasoning": "high" if family == "codex" else "provider default",
                                       "client_sha256": sha256(client.read_bytes()).hexdigest(), "uid": 1000,
                                       "network": "none", "started": time()})
    with ExitStack() as stack:
        gate = stack.enter_context(TemporaryDirectory(prefix="tt-gate-", dir="/tmp"))
        desk.gate = Path(gate)
        desk.gate.chmod(0o755)
        stack.enter_context(service(Socket(desk)))
        local = stack.enter_context(provider(desk, family, key, output, fixture=fixture))
        for stage in range(1, 7):
            if desk.state["final"]:
                break
            if desk.state["stage"] > stage:
                continue
            desk.open_stage = stage
            publish(stage, desk.archive, desk.issued, baseline=desk.b0)
            for attempt in range(1, 4):
                if family == "claude" and hasattr(local, "turn"):
                    local.turn = stage
                home = output / "home" / ("shared" if mode == "A" else f"R{stage}")
                logfile = output / f"R{stage}-{attempt}.jsonl"
                with (output / "stage-timeline.jsonl").open("a") as timeline:
                    timeline.write(json.dumps({"at": time(), "stage": stage, "attempt": attempt, "event": "client-start"}) + "\n")
                code = run_client(desk, family, client, contract, home, local, logfile,
                                  instruction(stage, retry=attempt > 1), history, duration=wall_time)
                identity = session_from(family, logfile)
                errors.append({"release": stage, "attempt": attempt, "exit_code": code,
                               "session": identity, "sealed": str(stage) in desk.state["seals"]})
                save(output / "native-runs.json", errors)
                if identity:
                    history = identity
                finished = str(stage) in desk.state["seals"] and (stage < 6 or bool(desk.state["final"]))
                if finished:
                    if mode == "B":
                        history = None
                    break
                if fixture is not None:
                    return {"checks": errors, "state": desk.state}
            else:
                return {"checks": errors, "state": desk.state}
    return {"checks": errors, "state": desk.state}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--family", choices=MODEL, required=True)
    parser.add_argument("--client", type=Path, required=True)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--admission", type=Path, required=True)
    parser.add_argument("--secrets", type=Path, required=True)
    parser.add_argument("--mode", choices=("A", "B"), default="A")
    parser.add_argument("--wall-time", type=int, default=5400)
    args = parser.parse_args()
    from .admit import hashfile
    receipt = read_json(args.admission)
    if (receipt.get("material"), receipt.get("interface"), receipt.get("scoring")) != (MATERIAL, C15_INTERFACE, SCORER):
        raise ValueError("The offline admission receipt must match the material, desk and scorer versions")
    local_id = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", args.image], text=True).strip()
    if receipt.get("image_id") != local_id:
        raise ValueError("The image differs from the offline admission receipt")
    material = {file.relative_to(ROOT / "public").as_posix(): hashfile(file)
                for file in sorted((ROOT / "public").rglob("*"))
                if file.is_file() and "__pycache__" not in file.parts}
    if material != receipt.get("public_tree"):
        raise ValueError("The public workstation differs from the offline admission receipt")
    if any(hashfile(args.bank / name) != expected for name, expected in receipt["bank"].items()):
        raise ValueError("The case bank differs from the offline admission receipt")
    if args.secrets.stat().st_mode & 0o077:
        raise ValueError("Provider credentials must be accessible only to the trusted owner")
    key = read_json(args.secrets)[KEY[args.family]]
    result = run(args.bank, args.output, args.image, args.family, args.client, key, args.catalog,
                 mode=args.mode, wall_time=args.wall_time)
    print(json.dumps({"family": args.family, "mode": args.mode,
                      "seals": sorted(result["state"]["seals"]), "intake": result["state"]["final"],
                      "native_attempts": len(result["checks"])}, ensure_ascii=False))
    return 0 if result["state"]["final"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
