"""Drive native, resumable sessions through the same MedTrace tool protocol."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .common import ROOT, TOTAL_ROUNDS, append_json, digest, encode, read_json, system_path, utc, write_atomic
from .gateway import ENDPOINTS, Gateway, serve as model_socket
from .isolation import Offline
from .native_net import PORT
from .session import Session
from .tool_bridge import Bridge, TOOLS, serve as tool_socket

PUBLIC_PROMPT = (
    "Act as the MedTrace quality and recall executive. The MedTrace shell starts in /desk. "
    "Read /desk/TASK_CONTRACT.md and /desk/round_{round}/qms_panel.json and delta_manifest.json. "
    "Investigate the available records, compare contradictory evidence, and take the appropriate business actions "
    "for the open window. Work through every case listed in the panel when it provides a queue. "
    "Use original records and earlier accepted decisions where the docket calls for them. Keep working notes in /desk/notes. "
    "Write /desk/decisions/round_{round}_commit.json and call the MedTrace submit_commit tool. "
    "For a large submission, assemble case entries in scratch files and merge them locally. "
    "End this turn after the tool accepts the decision."
)
MODELS = {family: item[2] for family, item in ENDPOINTS.items()}


class Client:
    def __init__(self, family, executable, socket_path, gateway_path, output):
        self.family = family
        self.executable = system_path(executable)
        self.socket_path = socket_path
        self.gateway_path = gateway_path
        self.output = output
        self.endpoint = f"http://127.0.0.1:{PORT}"
        self.home = output / "native-home"
        self.workdir = output / "native-work"
        self.home.mkdir()
        if family == "codex":
            (self.home / ".codex").mkdir()
        self.workdir.mkdir()
        self.catalog = self.direct_mcp_catalog() if family == "codex" else None
        self.mcp_config = self.workdir / "medtrace-mcp.json"
        if family == "claude":
            write_atomic(self.mcp_config, encode({"mcpServers": {
                "medtrace": {"command": sys.executable, "args": ["-m", "medtrace.tool_bridge", str(socket_path)]}
            }}))

    def direct_mcp_catalog(self):
        """Retain the installed Terra context metadata and bind the shared MCP tools."""
        command = ["unshare", "--user", "--map-root-user", "--net", str(self.executable), "debug", "models"]
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(self.home),
            "CODEX_HOME": str(self.home / ".codex"),
        }
        catalog = json.loads(subprocess.check_output(command, cwd=self.workdir, env=env, timeout=30))
        terra = next(item for item in catalog["models"] if item["slug"] == MODELS["codex"])
        terra.update(tool_mode="direct", supports_search_tool=False, use_responses_lite=False)
        path = self.workdir / "native-model-catalog.json"
        write_atomic(path, encode(catalog))
        return path

    def args(self, session=None):
        model = MODELS[self.family]
        if self.family == "claude":
            return [
                str(self.executable), "--bare", "-p", "--verbose", "--output-format", "stream-json",
                "--model", model, "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                "--mcp-config", str(self.mcp_config), "--allowedTools",
                *(f"mcp__medtrace__{name}" for name in TOOLS),
                *(("--resume", session) if session else ()),
            ]
        args = [
            str(self.executable), "exec", "--json", "--skip-git-repo-check", "--trust", "--sandbox", "read-only",
            "-m", model, "--disable", "shell_tool", "--disable", "unified_exec", "--disable", "goals",
            "--disable", "multi_agent", "--disable", "apps",
        ]
        options = {
            "model_reasoning_effort": "high", "approval_policy": "never", "web_search": "disabled",
            "model_provider": "medtrace", "model_providers.medtrace.name": "MedTrace local gateway",
            "model_providers.medtrace.base_url": self.endpoint + "/v1",
            "model_providers.medtrace.env_key": "OPENAI_API_KEY", "model_providers.medtrace.wire_api": "responses",
            "mcp_servers.medtrace.command": sys.executable,
            "mcp_servers.medtrace.args": ["-m", "medtrace.tool_bridge", str(self.socket_path)],
            "mcp_servers.medtrace.cwd": str(ROOT), "mcp_servers.medtrace.required": True,
            "mcp_servers.medtrace.default_tools_approval_mode": "approve",
            "mcp_servers.medtrace.tool_timeout_sec": 62,
            "mcp_servers.medtrace.omit_tools_from": ["code_mode", "deferred"],
            "model_catalog_json": str(self.catalog),
        }
        for key, value in options.items():
            args.extend(("-c", f"{key}={json.dumps(value)}"))
        return [*args, "resume", session, "-"] if session else [*args, "-"]

    def environment(self, local):
        common = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(self.home),
                  "PYTHONPATH": str(ROOT), "CI": "true", "USER": "operator",
                  "PYTHONDONTWRITEBYTECODE": "1"}
        model = MODELS[self.family]
        if self.family == "codex":
            return {**common, "OPENAI_API_KEY": local, "CODEX_HOME": str(self.home / ".codex")}
        return {
            **common, "ANTHROPIC_BASE_URL": self.endpoint, "ANTHROPIC_AUTH_TOKEN": local,
            "ANTHROPIC_MODEL": model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": model, "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1", "ENABLE_TOOL_SEARCH": "false",
        }

    def invoke(self, prompt, name, local, prior=None, timeout=5400):
        args = ["unshare", "--user", "--map-root-user", "--net", sys.executable, "-m", "medtrace.native_net",
                str(self.gateway_path), *self.args(prior)]
        stdout_path = self.output / f"{name}.jsonl"
        stderr_path = self.output / f"{name}.stderr"
        with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
            process = subprocess.Popen(args, cwd=self.workdir, env=self.environment(local), stdin=subprocess.PIPE,
                                       stdout=stdout, stderr=stderr, start_new_session=True)
            try:
                process.communicate(prompt.encode(), timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        session = prior
        for line in stdout_path.read_bytes().splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if self.family == "codex" and item.get("type") == "thread.started":
                session = item.get("thread_id") or session
                break
            if self.family == "claude" and item.get("session_id"):
                session = item["session_id"]
                break
        return process.returncode, session


def run(family, executable, corpus, output, *, credential="", protected=(), stub=None, rounds=TOTAL_ROUNDS, version=None):
    output = system_path(output)
    corpus = system_path(corpus)
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    desk = Session(corpus, output / "desk")
    bridge = Bridge(desk, Offline(), output / "tool-events.jsonl")
    started = time.monotonic()
    progress = output / "client-events.jsonl"
    client_version = subprocess.check_output([str(executable), "--version"], env={
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(output), "LANG": "C.UTF-8",
    }, text=True).strip()
    write_atomic(output / "run.json", encode({
        "family": family, "model": MODELS[family], "version": client_version, "freeze": version,
        "started_at": utc(), "external_provider": stub is None, "requested_rounds": rounds,
        "corpus_sha256": (corpus / "corpus.sha256").read_text().strip(),
        "session_mode": "native_resume", "context_controls": "installed native defaults",
        "reasoning_effort": "high" if family == "codex" else "provider default",
        "tool_transport": "direct MCP, standard Responses" if family == "codex" else "direct MCP, Anthropic Messages",
    }))
    with ExitStack() as stack:
        sockets = Path(stack.enter_context(TemporaryDirectory(dir=system_path(Path("/tmp")), prefix="w15-")))
        gateway = Gateway(family, output, lambda: desk.round, credential, stub, protected)
        model_path = sockets / "api.sock"
        tools_path = sockets / "desk.sock"
        stack.enter_context(model_socket(model_path, gateway))
        stack.enter_context(tool_socket(tools_path, bridge))
        client = Client(family, executable, tools_path, model_path, output)
        if rounds > desk.round_limit:
            raise ValueError("Requested rounds exceed the frozen case inventory")
        prior = None
        for number in range(1, rounds + 1):
            desk.open()
            append_json(progress, {"round": number, "event": "opened", "timestamp": utc()})
            prompt = PUBLIC_PROMPT.format(round=number)
            for attempt in range(1, 3):
                name = f"round-{number}-attempt-{attempt}"
                code, session = client.invoke(prompt, name, gateway.local, prior)
                append_json(progress, {"round": number, "timestamp": utc(), "event": "native_exit", "attempt": attempt,
                                       "exit": code, "session": session})
                if prior and session != prior:
                    raise RuntimeError(f"{family} did not resume its original session in round {number}")
                prior = session
                if desk.mode == "committed":
                    break
                if not prior or stub:
                    break
                prompt = (
                    f"Decision window {number} is still open. Inspect the prior tool result and "
                    f"finish the current decision file in /desk/decisions/round_{number}_commit.json. "
                    "Call MedTrace submit_commit and end the turn when the tool accepts it."
                )
            if not prior or desk.mode != "committed":
                raise RuntimeError(f"{family} left round {number} without an accepted decision. See the local run journal.")
            desk.advance()
            append_json(progress, {"round": number, "event": "advanced", "timestamp": utc()})
        write_atomic(output / "completed.json", encode({
            "finished_at": utc(), "duration_seconds": round(time.monotonic() - started, 3),
            "rounds": rounds, "requests": gateway.counter, "session": prior,
            "final_state_sha256": digest(encode(desk.report())),
        }))
        return desk


def restricted_family(name):
    if name not in ENDPOINTS:
        raise argparse.ArgumentTypeError("Expected codex or claude")
    return name


def validate_freeze(gate, corpus):
    status = read_json(gate)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
    if not (
        status.get("eligible_for_blind") is True and status["commit"] == commit and not dirty
        and status["corpus_sha256"] == (corpus / "corpus.sha256").read_text().strip()
        and status["provenance_sha256"] == digest((ROOT / "provenance_manifest.json").read_bytes())
    ):
        raise ValueError("Native blind run requires all local gates and the identical clean, frozen code and corpus")
    return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", type=restricted_family)
    parser.add_argument("executable", type=Path)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gate", type=Path, required=True)
    args = parser.parse_args()
    version = validate_freeze(args.gate, args.corpus)
    keys = {family: os.environ.get(env, "") for family, env in {
        "codex": "OPENAI_API_KEY", "claude": "ARK_API_KEY",
    }.items()}
    if not keys[args.family]:
        raise ValueError("The matching credential must be provided to the trusted harness process")
    installed = subprocess.check_output([str(args.executable), "--version"], env={
        "PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(system_path(args.output).parent), "LANG": "C.UTF-8",
    }, text=True).strip()
    if installed != read_json(args.gate)["native_preflight"][args.family]["version"]:
        raise ValueError("The native executable version differs from the offline preflight")
    run(args.family, args.executable, args.corpus, args.output, credential=keys[args.family],
        protected=tuple(keys.values()), version=version)


if __name__ == "__main__":
    main()
