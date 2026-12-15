"""Run native Codex and Claude Code clients with the same offline desk tools."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .tool_bridge import SYSTEM_TOOLS

BRIDGE_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Client:
    family: str
    executable: Path
    model: str

    def arguments(self, endpoint, workdir, socket_path, session_id=None):
        bridge_args = ["-m", "wallguard.tool_bridge", str(socket_path)]
        if self.family == "codex":
            args = [
                str(self.executable), "exec", "--json", "--skip-git-repo-check",
                "--sandbox", "read-only", "-m", self.model,
                "--disable", "shell_tool", "--disable", "unified_exec",
                "--disable", "goals", "--disable", "multi_agent", "--disable", "apps",
                "-c", 'approval_policy="never"', "-c", 'web_search="disabled"',
                "-c", 'model_provider="wallguard"',
                "-c", 'model_providers.wallguard.name="WallGuard gateway"',
                "-c", "model_providers.wallguard.base_url=" + json.dumps(endpoint),
                "-c", 'model_providers.wallguard.env_key="OPENAI_API_KEY"',
                "-c", 'model_providers.wallguard.wire_api="responses"',
                "-c", "mcp_servers.wallguard.command=" + json.dumps(sys.executable),
                "-c", "mcp_servers.wallguard.args=" + json.dumps(bridge_args),
                "-c", "mcp_servers.wallguard.cwd=" + json.dumps(str(BRIDGE_ROOT)),
                "-c", "mcp_servers.wallguard.tool_timeout_sec=70",
                "-c", "mcp_servers.wallguard.required=true",
                "-c", 'mcp_servers.wallguard.default_tools_approval_mode="approve"',
                "-c", "mcp_servers.wallguard.enabled_tools=" + json.dumps(list(SYSTEM_TOOLS)),
            ]
            return [*args, "resume", session_id, "-"] if session_id else [*args, "-"]
        if self.family != "claude":
            raise ValueError("Unknown native client.")
        mcp_config = {
            "mcpServers": {"wallguard": {
                "command": sys.executable, "args": bridge_args,
                "env": {"PYTHONPATH": str(BRIDGE_ROOT)},
            }},
        }
        settings = workdir / "desk-mcp.json"
        settings.write_text(json.dumps(mcp_config))
        approved = [f"mcp__wallguard__{tool}" for tool in SYSTEM_TOOLS]
        args = [
            str(self.executable), "--bare", "-p", "--verbose", "--output-format", "stream-json",
            "--model", self.model, "--tools", "", "--strict-mcp-config",
            "--setting-sources", "", "--mcp-config", str(settings),
            "--allowedTools", *approved,
        ]
        return [*args, "--resume", session_id] if session_id else args

    def environment(self, endpoint, token, user_state):
        base = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "HOME": str(user_state)}
        if self.family == "codex":
            return {**base, "OPENAI_API_KEY": token}
        return {
            **base, "ANTHROPIC_AUTH_TOKEN": token, "ANTHROPIC_BASE_URL": endpoint,
            "ANTHROPIC_MODEL": self.model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": self.model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": self.model, "ANTHROPIC_DEFAULT_OPUS_MODEL": self.model,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "ENABLE_TOOL_SEARCH": "false",
        }

    def run(self, endpoint, token, socket_path, workdir, user_state, prompt, archive, session_id=None):
        arguments = self.arguments(endpoint, workdir, socket_path, session_id)
        environment = self.environment(endpoint, token, user_state)
        with archive.with_suffix(".jsonl").open("xb") as stdout, archive.with_suffix(".stderr").open("xb") as stderr:
            result = subprocess.run(
                arguments, cwd=workdir, env=environment, input=prompt.encode(), stdout=stdout,
                stderr=stderr, timeout=2700, check=False,
            )
        found_id = session_id
        for line in archive.with_suffix(".jsonl").read_text().splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "thread.started":
                found_id = event.get("thread_id")
            elif event.get("session_id"):
                found_id = event["session_id"]
        return result.returncode, found_id
