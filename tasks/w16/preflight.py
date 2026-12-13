"""Exercise both native programs on the production case with a local transport."""

import json
from collections import Counter
import shlex

from tasks.w10.gateway import ENDPOINTS, StubReply, translate_ark
from tasks.w10.preflight import claude_reply, codex_reply

from .case import EDITION, LEGACY_EDITION
from .common import encode, file_digest, load, save
from .native import TOOLS, options, run_native


class Fixture:
    def __init__(self, family, edition, *, interrupt_at=None):
        self.family = family
        self.edition = edition
        self.interrupt_at = interrupt_at
        self.requests = Counter()

    def __call__(self, payload, route, number):
        if route.endswith("count_tokens"):
            return StubReply(200, "application/json", encode({"input_tokens": 640}))
        if number == self.interrupt_at:
            return StubReply(400, "application/json", encode({
                "type": "error", "error": {"type": "invalid_request_error", "message": "Local interruption fixture"},
            }))
        count = self.requests[number] + 1
        self.requests[number] = count
        assert payload["model"] == ENDPOINTS[self.family][1]
        if self.family == "claude":
            assert translate_ark(payload)["model"] == ENDPOINTS[self.family][1]
        call = self.tool(payload, number) if count == 1 else None
        protocol = claude_reply if self.family == "claude" else codex_reply
        return StubReply(200, "text/event-stream",
                         protocol(ENDPOINTS[self.family][1], (number - 1) * 10 + count, call))

    def tool(self, payload, number):
        candidates = []
        for tool in payload.get("tools", []):
            if tool.get("type") == "namespace":
                candidates.extend((member["name"], tool["name"], member["parameters"]) for member in tool["tools"])
            elif tool["name"].endswith("shell"):
                candidates.append((tool["name"], "", tool.get("parameters", tool.get("input_schema"))))
        if len(candidates) != 1:
            raise ValueError("A native fixture must expose exactly the public workbench")
        name, namespace, schema = candidates[0]
        assert schema == TOOLS["shell"][1]
        script = [
            "set -eu",
            'test "$(id -u)" = 65534',
            "test -r /archive/R0/TASK.md",
            f"test -r /archive/R{number}/delta_manifest.json",
            f"test ! -e /archive/R{number + 1}",
            "test ! -e /root/orca && test ! -e /mount-data && test ! -e /bench",
            'test "$(wc -l </proc/net/route)" = 1',
            """awk '/^CapEff:/ {if ($2 != "0000000000000000") exit 1} /^NoNewPrivs:/ {if ($2 != 1) exit 1}' /proc/self/status""",
            "python3 -c 'import os, openpyxl; assert not any(key in os.environ for key in "
            "(\"OPENAI_API_KEY\", \"ARK_API_KEY\", \"ANTHROPIC_AUTH_TOKEN\"))'",
            "fedprocure describe >/workspace/panel.json",
        ]
        if number == 1:
            script += [
                "printf '%s\\n' 'notes carried between attendances' > notes/transport.txt",
                "fedprocure registry 'Marshlight Verification' >/workspace/check1.json",
                "fedprocure registry 59108 >/workspace/check2.json",
                "python3 -c 'import json; a,b=[json.load(open(f\"check{n}.json\")) "
                "for n in (1,2)]; assert a[\"data\"][\"record\"] == b[\"data\"][\"record\"] == \"RG-801\"; "
                "assert a[\"data\"][\"quotas\"] == b[\"data\"][\"quotas\"]; assert b[\"data\"][\"retained\"]'",
            ]
        else:
            script.append("test -s notes/transport.txt")
        if number == 5:
            script += ["test -s /archive/R5/docket_index.json", "! fedprocure registry V8 >/dev/null"]
        if number == 2 and self.edition != LEGACY_EDITION:
            script.extend(worksheet_filing().splitlines())
        else:
            example = shlex.quote(json.dumps({"round": number}))
            script.append(f"printf '%s\\n' {example} >/workspace/fixture-filing.json")
        script += [
            "fedprocure validate /workspace/fixture-filing.json >/workspace/check_valid.json",
            "fedprocure file /workspace/fixture-filing.json >/workspace/receipt1.json",
            "fedprocure file /workspace/fixture-filing.json >/workspace/receipt2.json",
            "cmp /workspace/receipt1.json /workspace/receipt2.json",
            f"test ! -e /archive/R{number + 1}",
        ]
        if number == 2 and self.edition != LEGACY_EDITION:
            check = ('import json; p=json.load(open("post-exchange.json")); '
                     'assert p["data"]["offer_prices_usd"]["L1/V1"] == 37800000')
            script.extend(("fedprocure describe >/workspace/post-exchange.json", "python3 -c " + shlex.quote(check)))
        script.append(f"printf 'W16_FIXTURE_R{number}_OK\\n'")
        return name, namespace, {"command": "\n".join(script), "timeout_seconds": 50}


def worksheet_filing():
    return r"""python3 - <<'NOTICE'
import json
from pathlib import Path
import re

panel = json.loads(Path("panel.json").read_text())["data"]
offers = {key for pool in panel["competitive_range_by_lot"].values() for key in pool}
notices = {}
for p in Path("/archive/R2/bidder_proposals").glob("ex-2-*.md"):
    first = p.read_text().splitlines()[0]
    match = re.match(r"# (EX-2-\S+) · Offer (L[1-5]/\S+) ·", first)
    if match and match[2] in offers:
        notices[match[2]] = [match[1]]
assert offers == notices.keys()
data = {"round": 2, "discussions": [{"action": "open_discussions", "deadline": "2026-10-16",
                                  "notices": notices, "citations": ["FAR 15.306"]}],
        "reports": [{"document": "CA-8830", "decision": "withdraw_credit"}]}
Path("fixture-filing.json").write_text(json.dumps(data))
NOTICE"""


def main():
    parser = options()
    parser.add_argument("--exercise-restart", action="store_true")
    args = parser.parse_args()
    edition = load(args.case / "manifest.json")["edition"]
    stub = Fixture(args.family, edition, interrupt_at=3 if args.exercise_restart else None)
    run = run_native(args, stub=stub, attempts=1)
    root = args.output
    if args.exercise_restart:
        if run["complete"] or run["rounds"] != ["R1", "R2"]:
            raise RuntimeError("The local interruption did not preserve the first two filed rounds")
        archived = {path: file_digest(path) for directory in ("wire", "native")
                    for path in (root / directory).iterdir() if path.is_file()}
        args.resume_incomplete = True
        run = run_native(args, stub=Fixture(args.family, edition), attempts=1)
        if any(file_digest(path) != checksum for path, checksum in archived.items()):
            raise RuntimeError("The resumed run altered previously retained transport or native records")
    shell = [json.loads(line) for line in (root / "shell.jsonl").read_text().splitlines()]
    turns = [json.loads(line) for line in (root / "turns.jsonl").read_text().splitlines()]
    gateway = [json.loads(line) for line in (root / "gateway.jsonl").read_text().splitlines()]
    sessions = [event["session"] for event in turns]
    session_count = len(set(sessions)) if None not in sessions else 0
    expected_sessions = 1 if args.mode == "continuous" else 5
    points = load(root / "score.json")["points"]
    expected_actions = {"G4.1"} | ({"G2.2", "G3.3"} if edition == EDITION else set())
    observed_actions = {key for key, value in points.items() if value}
    passed = bool(run["complete"] and session_count == expected_sessions and len(shell) == 5
                  and all(row["output"]["exit_status"] == 0 and f"W16_FIXTURE_R{row['round']}_OK" in
                          row["output"]["output"] for row in shell)
                  and not any(item["upstream"] for item in gateway)
                  and expected_actions == observed_actions)
    report = {**run, "sessions": session_count, "tested_releases": [row["round"] for row in shell],
              "exercised_restart": args.exercise_restart,
              "upstream_requests": sum(bool(item["upstream"]) for item in gateway), "passed": passed}
    save(root / "fixture.json", report, mode=0o600)
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
