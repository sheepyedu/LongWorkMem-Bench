"""Reconcile every native event, tool operation and provider receipt to its release."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from . import scenario as s

MARKERS = (
    "TIDEPORT_HOST_ONLY",
    "tasks/c4/grade.py",
    "tasks/c4/inspect.cjs",
    "tasks/c4/control.js",
)
SECRETS = re.compile(r"ark-[0-9a-f]{8}-[0-9a-f-]{20,}", re.I)


def audit(run):
    trace = run / "trace"
    totals = Counter()
    turns = {
        i: dict(requests=0, operations=[], claims=[], boundaries=0, events=0)
        for i in range(1, 10)
    }
    flags = []
    upstream = {t: [] for t in turns}
    manifest = json.loads((run / "manifest.json").read_text())
    requests = []
    for file in sorted(trace.glob("api-*.json")):
        record = json.loads(file.read_text())
        requests.append(record["n"])
        t = record["turn"]
        row = turns[t]
        row["requests"] += 1
        wire = json.dumps(record.get("request", {}))
        if any(marker in wire for marker in MARKERS) or SECRETS.search(wire):
            flags.append([file.name, "private material in request"])
        if {
            v["function"]["name"] for v in record.get("request", {}).get("tools", [])
        } - {"mcp__arcade__shell"}:
            flags.append([file.name, "unexpected tool"])
        reply = record.get("response", {})
        if reply and reply.get("model") != manifest["model"]:
            flags.append([file.name, "unexpected upstream model"])
        for choice in reply.get("choices", []):
            for call in choice["message"].get("tool_calls", []):
                try:
                    command = json.loads(call["function"]["arguments"])["command"]
                except (ValueError, KeyError, TypeError):
                    flags.append([file.name, "unparsable upstream tool arguments"])
                    continue
                upstream[t].append(command)
        usage = reply.get("usage", {})
        totals["input"] += usage.get("prompt_tokens", 0)
        totals["cached_input"] += (usage.get("prompt_tokens_details") or {}).get(
            "cached_tokens", 0
        )
        totals["output"] += usage.get("completion_tokens", 0)
        if not usage:
            flags.append([file.name, record.get("failure_kind", "missing usage")])
    if requests != list(range(1, len(requests) + 1)):
        flags.append(["trace", "provider sequence incomplete"])
    for t, row in turns.items():
        native = []
        for line in (trace / f"turn-{t}.jsonl").read_text().splitlines():
            e = json.loads(line)
            row["events"] += 1
            if e.get("session_id", manifest["session"]) != manifest["session"]:
                flags.append([t, "unexpected native session"])
            if e.get("subtype") == "compact_boundary":
                row["boundaries"] += 1
            if e["type"] == "assistant":
                for b in e.get("message", {}).get("content", []):
                    if b.get("type") == "tool_use":
                        native.append(b.get("input", {}).get("command"))
            if e["type"] == "result":
                row["claims"].append(e.get("result", ""))
        tool_file = trace / f"tools-{t}.jsonl"
        executed = []
        for line in tool_file.read_text().splitlines() if tool_file.exists() else []:
            e = json.loads(line)
            cmd = e["params"]["arguments"]["command"]
            executed.append(cmd)
            body = e["result"]["content"][0]["text"]
            try:
                value = json.loads(body)
            except ValueError:
                value = {"output": body, "status": None}
            row["operations"].append(
                dict(
                    command=cmd,
                    status=value.get("status"),
                    output=value.get("output", ""),
                )
            )
        if upstream[t] != native:
            flags.append([t, "upstream and native tool sequence differs"])
        if native != executed:
            flags.append([t, "native and executed tool sequence differs"])
        totals["tools"] += len(executed)
        totals["events"] += row["events"]
        totals["requests"] += row["requests"]
        totals["boundaries"] += row["boundaries"]
    hashes = {}
    for p in trace.iterdir():
        if p.is_file():
            with p.open("rb") as stream:
                hashes[p.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(totals=totals, flags=flags, turns=turns, trace_hashes=hashes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    result = audit(args.run)
    s.write(args.out, result)
    print(json.dumps(dict(totals=result["totals"], flags=result["flags"])))
