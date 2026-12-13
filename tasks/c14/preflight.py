"""Verify both native tool transports without querying either provider."""

from argparse import ArgumentParser
import json
from types import SimpleNamespace
from pathlib import Path

from tasks.w10.gateway import ENDPOINTS, StubReply, translate_ark
from tasks.w10.preflight import claude_reply, codex_reply

from .common import sha_file, wire, write_json
from .engine import IMAGE
from .native import TOOLS, run_native


class Fixture:
    def __init__(self, family):
        self.family = family
        self.requests = 0
        self.tools = 0

    def __call__(self, payload, route, number):
        if route.endswith("count_tokens"):
            return StubReply(200, "application/json", wire({"input_tokens": 260}))
        self.requests += 1
        if self.family == "claude":
            assert translate_ark(payload)["model"] == ENDPOINTS[self.family][1]
        call = None
        if self.requests == 1:
            for tool in payload.get("tools", []):
                if tool.get("type") == "namespace":
                    for member in tool["tools"]:
                        if member["name"] == "shell":
                            assert member["parameters"] == TOOLS["shell"][1]
                            call = ("shell", tool["name"])
                elif tool["name"].endswith("shell"):
                    assert tool.get("parameters", tool.get("input_schema")) == TOOLS["shell"][1]
                    call = (tool["name"], "")
            if call is None:
                return StubReply(422, "application/json", wire({"message": "Shell schema is missing"}))
            self.tools += 1
            cmd = (
                "test \"$(id -u)\" = 1000 && test -r /archive/releases/R1/TASK_CONTRACT.md && "
                "test -r /archive/releases/R1/delta_manifest.json && "
                "test -z \"$(find /archive/releases/R1 -type f ! -readable -print -quit)\" && "
                "test ! -e /archive/releases/R2 && test ! -e /bench && test ! -e /case && "
                "test ! -e /root/orca && test ! -e /mount-data && "
                "awk '/^CapEff:/ {if ($2 != \"0000000000000000\") exit 1} /^NoNewPrivs:/ {if ($2 != 1) exit 1}' /proc/self/status && "
                "test \"$(wc -l </proc/net/route)\" = 1 && eco-cli describe-contract --json && "
                "echo C14_NATIVE_FIXTURE_OK"
            )
            call = (*call, {"command": cmd, "timeout_seconds": 25})
        function = claude_reply if self.family == "claude" else codex_reply
        return StubReply(200, "text/event-stream",
                         function(ENDPOINTS[self.family][1], self.requests, call))


def main():
    parser = ArgumentParser()
    parser.add_argument("family", choices=("claude", "codex"))
    parser.add_argument("case", type=Path)
    parser.add_argument("pdk", type=Path)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--catalog", type=Path)
    a = parser.parse_args()
    stub = Fixture(a.family)
    run_native(SimpleNamespace(**vars(a), mode="continuous", image=IMAGE), stub=stub, rounds=1, attempts=1)
    shell_log = a.output / "shell.jsonl"
    checks = [json.loads(line)["output"] for line in shell_log.read_text().splitlines()] if shell_log.exists() else []
    passed = len(checks) == 1 and checks[0]["exit_status"] == 0 and "C14_NATIVE_FIXTURE_OK" in checks[0]["output"]
    result = {"family": a.family, "requests": stub.requests, "tool_checks": stub.tools,
              "case_sha256": sha_file(a.case / "case.json"), "client_sha256": sha_file(a.executable),
              "catalog_sha256": sha_file(a.catalog) if a.catalog else None,
              "passed": stub.tools == 1 and passed}
    write_json(a.output / "fixture.json", result)
    print(result)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
