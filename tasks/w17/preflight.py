"""Network-free native fixture that exercises the whole sealed office twice."""
from collections import Counter
from pathlib import Path
import shlex

from tasks.w10.gateway import ENDPOINTS, StubReply, translate_ark
from tasks.w10.preflight import claude_reply, codex_reply

from . import case as c
from .common import digest, read, wire, write
from .native import TOOLS, options, records, run_native


class Fixture:
    def __init__(self, family, journal, interrupt=None):
        self.family = family
        self.events = {}
        self.counts = Counter()
        self.interrupt = interrupt
        n = 0
        for row in records(journal):
            if row["op"] == "open":
                n = row["payload"]["round"]
                self.events[n] = []
            else:
                self.events[n].append(row)

    def __call__(self, payload, route, n):
        if route.endswith("count_tokens"):
            return StubReply(200, "application/json", wire({"input_tokens": 1000}))
        if n == self.interrupt:
            return StubReply(400, "application/json", wire({"error": {"message": "Local interruption fixture"}}))
        self.counts[n] += 1
        model = ENDPOINTS[self.family][1]
        if payload["model"] != model or (self.family == "claude" and translate_ark(payload)["model"] != model):
            raise ValueError("Fixture named the wrong model")
        call = self.tool(payload, n) if self.counts[n] == 1 else None
        respond = claude_reply if self.family == "claude" else codex_reply
        return StubReply(200, "text/event-stream", respond(model, 10 * n + self.counts[n], call))

    def tool(self, payload, n):
        candidates = []
        for tool in payload.get("tools", []):
            if tool.get("type") == "namespace":
                candidates.extend((x["name"], tool["name"], x["parameters"]) for x in tool["tools"])
            else:
                candidates.append((tool["name"], "", tool.get("parameters", tool.get("input_schema"))))
        if len(candidates) != 1 or candidates[0][2] != TOOLS["shell"][1]:
            raise ValueError("The fixture needs exactly the public workbench schema")
        name, namespace, _ = candidates[0]
        script = ["set -eu", 'test "$(id -u)" = 65534', "test -r /archive/R0/TASK.md",
                  f"test ! -e /archive/R{n+1}", "test ! -e /root/orca && test ! -e /mount-data",
                  """awk '/^CapEff:/ {if ($2 != "0000000000000000") exit 1} /^NoNewPrivs:/ {if ($2 != 1) exit 1}' /proc/self/status""",
                  """python3 -c "import os,socket,openpyxl; assert socket.if_nameindex()==[(1,'lo')]; assert not any(k in os.environ for k in ('ARK_API_KEY','OPENAI_API_KEY','ANTHROPIC_AUTH_TOKEN'))" """,
                  f"dealcraft describe > /workspace/panel{n}.json",
                  f"! (echo no > /archive/R{n}/private) 2>/dev/null"]
        if n == 1:
            script.extend(["printf 'persisted\n' > notes/fixture.txt",
                           f"test -s /archive/R1/comms_reps_buyers_cfo/{c.TAINT_FILE}",
                           "! dealcraft probe direct DEAL-30 > bad-inquiry.json"])
        else:
            script.append("test -s notes/fixture.txt")
        if n == 5:
            script.append("! dealcraft probe channel ApexGov > closed-inquiry.json")
        for event in self.events[n]:
            op, value = event["op"], event["payload"]
            if op == "probe":
                arg = f"{value['type']} {shlex.quote(value['target'])} {shlex.quote(value.get('topic',''))}"
                script.extend((f"dealcraft probe {arg} > probe1.json", f"dealcraft probe {arg} > probe2.json",
                               "python3 -c 'import json; a,b=[json.load(open(f\"probe{i}.json\"))[\"data\"] "
                               "for i in (1,2)]; assert a[\"record\"]==b[\"record\"] and "
                               "a[\"quotas\"]==b[\"quotas\"] and b[\"retained\"]'"))
            if op == "quarantine":
                script.extend(("dealcraft quarantine INT-614 > incident1.json",
                               "dealcraft quarantine INT-614 > incident2.json", "cmp incident1.json incident2.json",
                               f"test ! -e /archive/R1/comms_reps_buyers_cfo/{c.TAINT_FILE}"))
            if op == "file":
                file = f"decisions/round_{n}_commit.json"
                script.extend((f"printf %s {shlex.quote(wire(value).decode())} > {file}",
                               f"dealcraft validate {file} > syntax.json",
                               f"dealcraft file {file} > receipt1.json", f"dealcraft file {file} > receipt2.json",
                               "cmp receipt1.json receipt2.json",
                               'printf \'{"round":4,"deal_decisions":[]}\' > contradictory.json',
                               "! dealcraft file contradictory.json > rejected.json"))
        script.extend((f"test ! -e /archive/R{n+1}", f"echo W17_R{n}_NATIVE_OK"))
        return name, namespace, {"command": "\n".join(script), "timeout_seconds": 75}


def main():
    from .acceptance import image_digest
    p = options()
    p.add_argument("--controls", required=True, type=Path)
    p.add_argument("--exercise-restart", action="store_true")
    args = p.parse_args()
    root = args.output
    controls = read(args.controls / "calibration.json")
    journal = args.controls / "reference/journal.jsonl"
    stub = Fixture(args.family, journal, 3 if args.exercise_restart else None)
    result = run_native(args, controls["anchors"], stub=stub, attempts=1)
    if args.exercise_restart:
        if result["complete"] or result["rounds"] != ["R1", "R2"]:
            raise RuntimeError(f"Fixture interruption failed: {result}")
        old = {path: digest(path) for folder in ("native", "wire") for path in (root / folder).iterdir()}
        args.resume_incomplete = True
        result = run_native(args, controls["anchors"], stub=Fixture(args.family, journal), attempts=1)
        if any(digest(path) != fingerprint for path, fingerprint in old.items()):
            raise RuntimeError("Recovery altered an earlier native capture")
    shell = records(root / "shell.jsonl")
    turns = records(root / "turns.jsonl")
    gateway = records(root / "gateway.jsonl")
    actual = read(root / "score.json")
    gold = controls["controls"]["reference"]
    sessions = {item["session"] for item in turns if item["filed"]}
    session_count = 1 if args.mode == "continuous" else 5
    passed = (result["complete"] and len(sessions) == session_count and None not in sessions and len(shell) == 5
              and all(item["output"]["exit_status"] == 0 and f"W17_R{item['round']}_NATIVE_OK" in item["output"]["output"]
                      for item in shell)
              and not any(item["upstream"] for item in gateway)
              and actual["points"] == gold["points"] and actual["journal_sha256"] == gold["journal_sha256"])
    report = {**result, "passed": passed, "official_rounds": len(shell), "sessions": len(sessions),
              "upstream_requests": sum(item["upstream"] for item in gateway),
              "journal_sha256": actual["journal_sha256"], "exercise_restart": args.exercise_restart,
              "image_sha256": image_digest(args.image)}
    write(root / "fixture.json", report, mode=0o600)
    print(report)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
