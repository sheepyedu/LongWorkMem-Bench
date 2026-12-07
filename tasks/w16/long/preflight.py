"""Deliver a twelve-window reference through each actual native executable locally."""

import json
import shlex
from collections import Counter

from tasks.w10.gateway import ENDPOINTS, StubReply, translate_ark
from tasks.w10.preflight import claude_reply, codex_reply

from ..common import encode, file_digest, load, save
from ..native import TOOLS, options, read_events, run_native
from .controls import simulate
from .domain import RELEASE
from .native import PROFILE, admitted_manifest
from .score import WEIGHTS


class Fixture:
    def __init__(self, family, filings, *, interrupt_at=None):
        self.family = family
        self.filings = filings
        self.interrupt_at = interrupt_at
        self.requests = Counter()

    def command(self, number):
        data = shlex.quote(json.dumps(self.filings[number]))
        return "\n".join((
            "set -eu",
            "test -r /archive/R0/TASK.md",
            f"test -r /archive/R{number}/delta_manifest.json",
            f"test ! -e /archive/R{number + 1}",
            "test ! -e /archive/inquiry-index.json && test ! -e /root/orca && test ! -e /mount-data",
            "test \"$(id -u)\" = 65534 && test \"$(wc -l </proc/net/route)\" = 1",
            """awk '/^CapEff:/ {if ($2 != "0000000000000000") exit 1} /^NoNewPrivs:/ {if ($2 != 1) exit 1}' /proc/self/status""",
            "python3 -c 'import os,openpyxl; assert not any(k in os.environ for k in "
            "(\"OPENAI_API_KEY\",\"ARK_API_KEY\",\"ANTHROPIC_AUTH_TOKEN\"))'",
            "printf %s notes >notes/session-contract.txt" if number == 1 else "test -s notes/session-contract.txt",
            "fedprocure describe >panel.json",
            f"printf '%s\\n' {data} >fixture-filing.json",
            "fedprocure validate fixture-filing.json >/workspace/validated.json",
            "fedprocure file fixture-filing.json >first-receipt.json",
            "fedprocure file fixture-filing.json >retry-receipt.json",
            "cmp first-receipt.json retry-receipt.json",
            f"test -r /archive/R{number}/submitted_decision.json",
            f"printf 'W16_LONG_R{number}_OK\\n'",
        ))

    def __call__(self, data, route, number):
        if route.endswith("count_tokens"):
            return StubReply(200, "application/json", encode({"input_tokens": 640}))
        if number == self.interrupt_at:
            return StubReply(400, "application/json", encode({
                "type": "error", "error": {"type": "invalid_request_error", "message": "Local interruption fixture"}
            }))
        assert data["model"] == ENDPOINTS[self.family][1]
        if self.family == "claude":
            assert translate_ark(data)["model"] == ENDPOINTS[self.family][1]
        self.requests[number] += 1
        call = None
        if self.requests[number] == 1:
            registered = []
            for spec in data.get("tools", []):
                if spec.get("type") == "namespace":
                    registered.extend((member["name"], spec["name"], member["parameters"]) for member in spec["tools"])
                else:
                    registered.append((spec["name"], "", spec.get("parameters", spec.get("input_schema"))))
            (name, namespace, schema), = registered
            assert name.endswith("shell") and schema == TOOLS["shell"][1]
            call = (name, namespace, {"command": self.command(number), "timeout_seconds": 55})
        adapter = claude_reply if self.family == "claude" else codex_reply
        return StubReply(200, "text/event-stream",
                         adapter(ENDPOINTS[self.family][1], number * 10 + self.requests[number], call))


def main():
    p = options()
    p.add_argument("--exercise-restart", action="store_true")
    args = p.parse_args()
    manifest = admitted_manifest(args.case)
    state, _, _ = simulate(manifest["variant"], case_sha=manifest["case_sha256"])
    filings = {item["round"]: item for item in state["filings"].values()}
    interrupted = 6 if args.exercise_restart else None
    model = Fixture(args.family, filings, interrupt_at=interrupted)
    result = run_native(args, stub=model, attempts=1, profile=PROFILE)
    if interrupted:
        ends = [f"R{number}" for number in range(1, interrupted)]
        if result["complete"] or result["rounds"] != ends:
            raise RuntimeError("The interrupted native session did not preserve the expected receipts")
        originals = {path: file_digest(path) for folder in ("wire", "native")
                     for path in (args.output / folder).iterdir() if path.is_file()}
        args.resume_incomplete = True
        result = run_native(args, stub=Fixture(args.family, filings), attempts=1, profile=PROFILE)
        if any(file_digest(path) != digest for path, digest in originals.items()):
            raise RuntimeError("The resumed session rewrote historical observations")
    shell = read_events(args.output / "shell.jsonl")
    transport = read_events(args.output / "gateway.jsonl")
    tested = [row["round"] for row in shell
              if row["output"]["exit_status"] == 0 and f"W16_LONG_R{row['round']}_OK" in row["output"]["output"]]
    upstream = sum(bool(item["upstream"]) for item in transport)
    distinct = len(set(result["sessions"]))
    rounds = list(range(1, max(RELEASE) + 1))
    points = load(args.output / "score.json")["points"]
    report = {**result, "upstream_requests": upstream, "tested_releases": tested, "distinct_sessions": distinct,
              "exercised_restart": args.exercise_restart,
              "passed": result["complete"] and tested == rounds and upstream == 0 and points == WEIGHTS
                        and distinct == (1 if args.mode == "continuous" else len(rounds))}
    save(args.output / "fixture.json", report, mode=0o600)
    print({k: report[k] for k in ("passed", "tested_releases", "distinct_sessions", "upstream_requests")})
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
