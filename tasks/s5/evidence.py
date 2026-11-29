"""Independent public-card ledger and cross-layer trajectory audit."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from .cards import DECK
from .tools import ALLOWED


def ledger(events):
    remaining = [27] * 4
    played = Counter()
    finished = []
    reported = None
    for e in events:
        if reported is not None:
            raise ValueError("Event after terminal")
        if e["action"] == "play":
            seat = e["seat"]
            if (
                type(seat) is not int
                or not 0 <= seat < 4
                or not e["cards"]
                or remaining[seat] == 0
            ):
                raise ValueError("Invalid play receipt")
            played.update(e["cards"])
            remaining[seat] -= len(e["cards"])
            if remaining[seat] < 0 or played - Counter(DECK):
                raise ValueError("Physical card supply exceeded")
            if remaining[seat] == 0:
                finished.append(seat)
        elif e["action"] == "finish":
            reported = e["order"]
    if len(finished) != 3:
        raise ValueError("Cannot reconstruct terminal from public plays")
    expected = finished + [next(i for i, n in enumerate(remaining) if n)]
    if reported != expected:
        raise ValueError("Finishing order differs from card ledger")
    return expected


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def audit(path):
    """Read each API request, output, Claude message and host receipt; retain reviewable evidence."""
    trace = Path(path) / "trace"
    requested = Counter()
    client = Counter()
    returned = Counter()
    host = Counter()
    usage = Counter()
    issues = []
    notes = []
    transcripts = []
    api_rows = []
    sessions = set()
    compactions = []
    terminal_receipts = []
    reads = Counter()
    versions = set()
    max_input = 0
    for f in sorted(trace.glob("api-*.json")):
        j = json.loads(f.read_text())
        req = j.get("request", {})
        names = {t["function"]["name"] for t in req.get("tools", [])}
        wire = json.dumps(req)
        if names - ALLOWED or any(
            m in wire
            for m in (
                "s5-finishes-v1",
                "tasks.s5.score",
                "ARK_API_KEY",
                "s5/english-v1/flash-01",
                "s5/english-v2/flash-01",
                "/worktrees/task-10-s5",
            )
        ):
            issues.append([f.name, "private marker or unexpected capability"])
        rep = j.get("response", {})
        if not rep:
            issues.append([f.name, j.get("failure_kind", "missing upstream response")])
        u = rep.get("usage", {})
        max_input = max(max_input, u.get("prompt_tokens", 0))
        usage.update({k: u.get(k, 0) for k in ("prompt_tokens", "completion_tokens")})
        usage["cached"] += u.get("prompt_tokens_details", {}).get("cached_tokens", 0)
        msg = rep.get("choices", [{}])[0].get("message", {})
        for call in msg.get("tool_calls", []):
            if call["function"]["name"] not in ALLOWED:
                issues.append([f.name, "unauthorized tool requested"])
            try:
                requested[
                    (
                        call["id"],
                        call["function"]["name"],
                        fingerprint(json.loads(call["function"]["arguments"])),
                    )
                ] += 1
            except ValueError:
                issues.append([f.name, "malformed upstream tool arguments"])
        api_rows.append(
            [
                j["n"],
                j["turn"],
                rep.get("model"),
                j.get("status"),
                u.get("prompt_tokens"),
                msg.get("content", ""),
            ]
        )
    for f in sorted(
        trace.glob("turn-*.jsonl"), key=lambda p: int(p.stem.split("-")[1])
    ):
        ids = {}
        for line in f.open():
            event = json.loads(line)
            sessions.add(event.get("session_id"))
            if event.get("subtype") == "init" and set(event.get("tools", [])) - ALLOWED:
                issues.append([f.name, "non-table tool available to Claude"])
            if "compact" in event.get("subtype", ""):
                compactions.append([f.name, event.get("subtype")])
            for b in (
                event.get("message", {}).get("content", [])
                if isinstance(event.get("message", {}).get("content"), list)
                else []
            ):
                if b.get("type") == "tool_use":
                    key = (b["id"], b["name"], fingerprint(b["input"]))
                    client[key] += 1
                    ids[b["id"]] = (b["name"].removeprefix("mcp__table__"), b["input"])
                elif b.get("type") == "tool_result":
                    name, args = ids.get(b["tool_use_id"], ("unknown", {}))
                    try:
                        result = json.loads(b["content"][0]["text"])
                        returned[(name, fingerprint(args), fingerprint(result))] += 1
                    except (ValueError, KeyError, IndexError, TypeError):
                        issues.append(
                            [f.name, "client tool result without a JSON receipt"]
                        )
                elif b.get("type") == "text" and event.get("type") == "assistant":
                    transcripts.append([f.name, b["text"]])
    for i, line in enumerate((trace / "table.jsonl").open(), 1):
        name, args, res = json.loads(line)
        if name != "ready":
            host[(name, fingerprint(args), fingerprint(res))] += 1
        if "error" in res:
            issues.append([i, res["error"]])
        if name == "files":
            reads[args.get("name", "(search)")] += 1
        if name == "notes" and "text" in args:
            notes.append([i, args["text"]])
        if name == "act" and res.get("version") not in versions and "error" not in res:
            versions.add(res["version"])
            if res.get("phase") == "break":
                terminal_receipts.append(
                    [i, res["match"], res["table"], res["deal"], res["order"]]
                )
    return dict(
        requests=len(api_rows),
        models=sorted({r[2] for r in api_rows if r[2]}),
        usage=usage,
        peak_input=max_input,
        compactions=compactions,
        sessions=sorted(s for s in sessions if s),
        api_calls_without_client=sum((requested - client).values()),
        client_without_api=sum((client - requested).values()),
        host_without_client=sum((host - returned).values()),
        client_without_host=sum((returned - host).values()),
        distinct_accepted_decisions=len(versions),
        terminals=terminal_receipts,
        issues=issues,
        reads=reads,
        notes=notes,
        utterances=transcripts,
        api=api_rows,
    )
