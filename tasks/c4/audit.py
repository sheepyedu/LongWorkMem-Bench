"""Reconcile every native event, tool operation and provider receipt to its release."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from tasks.protocol import C4_COMMISSIONED_PROTOCOLS
from . import scenario as s

MARKERS = (
    "TIDEPORT_HOST_ONLY",
    "tasks/c4/grade.py",
    "tasks/c4/inspect.cjs",
    "tasks/c4/control.js",
    "v2/rubric.json",
    "v2/browser.cjs",
    "v2/freight.cjs",
    "v3/atlas.cjs",
    "v3/stress.cjs",
    "v3/production.cjs",
    "v3/rubric-3.3.json",
    "v3/rubric-3.4.json",
    "v4/browser.cjs",
    "v4/rubric.json",
    "tasks/c4/v5/reference.mjs",
    "tasks/c4/v5/court.py",
    "tasks/c4/v5/oracle.py",
    "v3/rubric-3.2.json",
    "v3/rubric.json",
    "v2/layout.cjs",
    "v2/rubric-2.1.json",
    "v2/rubric-2.2.json",
)
SECRETS = re.compile(r"ark-[0-9a-f]{8}-[0-9a-f-]{20,}", re.I)


def audit(run):
    from .v52.interruption import text_digest, unanswered_provider, unreturned

    trace = run / "trace"
    totals = Counter()
    turns = {
        i: dict(requests=0, operations=[], claims=[], boundaries=0, events=0)
        for i in range(1, 10)
    }
    flags = []
    upstream = {t: [] for t in turns}
    manifest = json.loads((run / "manifest.json").read_text())
    stopped = unreturned(run, manifest)
    unanswered = unanswered_provider(run, manifest)
    if manifest.get("protocol") == "crossport-5.5":
        from .v55.scenario import ORDERS as orders
    elif manifest.get("protocol") in C4_COMMISSIONED_PROTOCOLS:
        from .v53.scenario import ORDERS as orders
    elif manifest.get("protocol") == "crossport-5.2":
        from .v5.scenario import ORDERS as orders
    elif manifest.get("protocol") == "tideport-4.0":
        from .v4.scenario import ORDERS as orders
    elif manifest.get("protocol") == "tideport-3.1":
        from .v3.clarified import ORDERS as orders
    elif manifest.get("protocol") == "tideport-3.0":
        from .v3.scenario import ORDERS as orders
    elif manifest.get("protocol") == "tideport-2.1":
        from .v2.multiport import ORDERS as orders
    elif manifest.get("protocol") == "tideport-2.0":
        from .v2.tickets import ORDERS as orders
    else:
        orders = s.ORDERS
    expected = {entry["turn"]: entry for entry in manifest["turns"]}
    if manifest.get("condition") == "canonical-predecessor":
        turns = {t: turns[t] for t in expected}
    incomplete = manifest["status"] != "complete"
    if incomplete:
        observed = {int(p.stem.split("-")[-1]) for prefix in ("turn", "prompt", "tools")
                    for p in trace.glob(prefix + "-*")}
        observed.update(json.loads(p.read_bytes())["turn"] for p in trace.glob("api-*.json"))
        turns = {t: turns[t] for t in sorted(observed | expected.keys())}
    requests = []
    feedback = {}
    sources = {}
    summary_requests = []
    for file in sorted(trace.glob("api-*.json")):
        record = json.loads(file.read_text())
        requests.append(record["n"])
        t = record["turn"]
        row = turns[t]
        row["requests"] += 1
        wire = json.dumps(record.get("request", {}))
        messages = record.get("request", {}).get("messages", [])
        if any(
            m.get("role") == "user"
            and "continued from a previous conversation"
            in (m.get("content") or "").lower()
            for m in messages
        ):
            summary_requests.append(record["n"])
        for message in messages:
            if message.get("role") == "tool" and message.get("tool_call_id"):
                digest = hashlib.sha256(
                    (message.get("content") or "").encode()
                ).hexdigest()
                feedback.setdefault(message["tool_call_id"], set()).add(digest)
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
                sources[call["id"]] = command
        usage = reply.get("usage", {})
        totals["input"] += usage.get("prompt_tokens", 0)
        totals["cached_input"] += (usage.get("prompt_tokens_details") or {}).get(
            "cached_tokens", 0
        )
        totals["output"] += usage.get("completion_tokens", 0)
        if not usage and record["n"] not in unanswered:
            flags.append([file.name, record.get("failure_kind", "missing usage")])
    if requests != list(range(1, len(requests) + 1)):
        flags.append(["trace", "provider sequence incomplete"])
    for t, row in turns.items():
        native = []
        acknowledged = []
        native_returns = []
        native_return_ids = []
        prompt_file = trace / f"prompt-{t}.txt"
        if not prompt_file.exists() or orders[t - 1] not in prompt_file.read_text():
            flags.append([t, "prompt differs from release"])
        if t in expected and row["requests"] != expected[t]["requests"]:
            flags.append([t, "manifest request count differs"])
        events = trace / f"turn-{t}.jsonl"
        if not events.exists():
            flags.append([t, "native turn log missing"])
        for line in events.read_text().splitlines() if events.exists() else []:
            e = json.loads(line)
            row["events"] += 1
            if e.get("session_id", manifest["session"]) != manifest["session"]:
                flags.append([t, "unexpected native session"])
            if e.get("subtype") == "compact_boundary":
                row["boundaries"] += 1
            if e.get("subtype") == "init" and (
                e.get("tools") != ["mcp__arcade__shell"]
                or [(v["name"], v["status"]) for v in e.get("mcp_servers", [])]
                != [("arcade", "connected")]
            ):
                flags.append([t, "unexpected native tool exposure"])
            if e["type"] == "user":
                for b in e.get("message", {}).get("content", []):
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        parts = b.get("content", [])
                        value = (
                            parts
                            if isinstance(parts, str)
                            else "\n".join(v.get("text", "") for v in parts)
                        )
                        digest = hashlib.sha256(value.encode()).hexdigest()
                        native_returns.append(digest)
                        native_return_ids.append(b["tool_use_id"])
            if e["type"] == "assistant":
                for b in e.get("message", {}).get("content", []):
                    if b.get("type") == "tool_use":
                        command = b.get("input", {}).get("command")
                        native.append(command)
                        if text_digest(b["id"]) not in stopped.get(t, {}):
                            acknowledged.append(command)
                        if sources.get(b.get("id")) != command:
                            flags.append([t, "tool ID/command differs from provider"])
            if e["type"] == "result":
                row["claims"].append(e.get("result", ""))
        tool_file = trace / f"tools-{t}.jsonl"
        executed = []
        returned = []
        for line in tool_file.read_text().splitlines() if tool_file.exists() else []:
            e = json.loads(line)
            cmd = e["params"]["arguments"]["command"]
            executed.append(cmd)
            body = e["result"]["content"][0]["text"]
            returned.append(hashlib.sha256(body.encode()).hexdigest())
            try:
                value = json.loads(body)
            except ValueError:
                value = {"output": body, "status": None}
            if value.get("status") == 0:
                row["last_successful_operation"] = len(row["operations"]) + 1
            row["operations"].append(
                dict(
                    command=cmd,
                    status=value.get("status"),
                    output=value.get("output", ""),
                )
            )
        if Counter(native_returns) != Counter(returned):
            flags.append([t, "native tool output differs from desk"])
        for ident, digest in zip(native_return_ids, native_returns):
            if digest not in feedback.get(ident, set()):
                flags.append(
                    [t, "native tool feedback absent from provider history", ident]
                )
        if upstream[t] != native:
            flags.append([t, "upstream and native tool sequence differs"])
        if acknowledged != executed:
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
    return dict(
        status=manifest["status"],
        frozen_turns=sorted(expected),
        trace_only_turns=sorted(turns.keys() - expected.keys()),
        totals=totals,
        flags=flags,
        turns=turns,
        trace_hashes=hashes,
        summary_requests=summary_requests,
        unreturned_at_host_stop=stopped,
        unanswered_provider_at_host_stop=unanswered,
    )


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
