"""Prove the boundary between a stopped native CC invocation and its continuation."""

import hashlib
import json

from ..grade import fingerprint
from ..v5 import replay

HOST_STOP = "host process interrupted during unfinished release"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text_digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def json_lines(path):
    with path.open("rb") as stream:
        yield from map(json.loads, stream)


def pending_tools(events):
    pending = {}
    for event in json_lines(events):
        for part in event.get("message", {}).get("content", []):
            if not isinstance(part, dict):
                continue
            if event["type"] == "assistant" and part["type"] == "tool_use":
                pending[part["id"]] = part["input"]["command"]
            elif event["type"] == "user" and part["type"] == "tool_result":
                pending.pop(part["tool_use_id"], None)
        if event["type"] == "result":
            raise ValueError(
                "The original invocation already returned a terminal result"
            )
    return {
        text_digest(ident): text_digest(command) for ident, command in pending.items()
    }


def unreturned(run, manifest):
    """Verify any pre-stop native tool requests that never received a result."""
    info = manifest.get("continuation") or {}
    if info.get("trigger") != HOST_STOP or manifest["status"] != "complete":
        return {}
    turn = info["partial_release"]
    previous = info["previous_calls"]
    start = previous - info["partial_release_calls"] + 1
    if (
        not info.get("same_session")
        or not 1 <= turn <= len(manifest["turns"])
        or not 1 <= start <= previous
        or info["previously_frozen"] != turn - 1
        or start != 1 + sum(r["requests"] for r in manifest["turns"][: turn - 1])
    ):
        raise ValueError("Inconsistent interruption boundary")
    original = run / "interruption" / f"turn-{turn}.jsonl"
    pending = pending_tools(original)
    if (
        digest(original) != info["original_stream_sha256"]
        or pending != info["pending_tool_hashes"]
    ):
        raise ValueError("Changed original interruption stream or pending tool list")
    with (run / "trace" / original.name).open("rb") as joined:
        prefix = original.read_bytes()
        if joined.read(len(prefix)) != prefix:
            raise ValueError("Joined native stream lost the pre-interruption prefix")
        returned = set()
        for line in joined:
            event = json.loads(line)
            for part in event.get("message", {}).get("content", []):
                if not isinstance(part, dict):
                    continue
                if part["type"] == "tool_result" and event["type"] == "user":
                    returned.add(text_digest(part["tool_use_id"]))
                if part["type"] == "tool_use" and text_digest(part["id"]) in pending:
                    raise ValueError("Reused interrupted native tool ID")
    matched = {}
    for n in range(start, previous + 1):
        record = json.loads((run / "trace" / f"api-{n:04}.json").read_bytes())
        if (record["turn"], record["n"]) != (turn, n):
            raise ValueError("Changed pre-interruption provider sequence")
        for choice in (record.get("response") or {}).get("choices", []):
            for call in choice["message"].get("tool_calls") or []:
                key = text_digest(call["id"])
                if key in pending:
                    command = json.loads(call["function"]["arguments"])["command"]
                    if key in matched or pending[key] != text_digest(command):
                        raise ValueError(
                            "Ambiguous or changed interrupted provider command"
                        )
                    matched[key] = pending[key]
    if matched != pending:
        raise ValueError(
            "Interrupted native tool request missing from the provider record"
        )
    return {turn: {k: v for k, v in pending.items() if k not in returned}}


def verify(run, manifest, desk, image, compact_window):
    if manifest["status"] != "error" or manifest["image"] != image:
        raise ValueError("A stopped CC process and its original image are required")
    if manifest.get("native_compact_window") != compact_window or any(
        manifest.get(k) != value for k, value in desk.edition_hashes().items()
    ):
        raise ValueError(
            "The native window, material and evaluator must match the stopped run"
        )
    cutoff = len(manifest["turns"]) + 1
    if not 1 <= cutoff <= 9 or [r["turn"] for r in manifest["turns"]] != list(
        range(1, cutoff)
    ):
        raise ValueError(
            "The stopped run has no unfinished release after its signed prefix"
        )
    for row in manifest["turns"]:
        t = row["turn"]
        record = json.loads((run / "receipts" / f"day-{t}.json").read_bytes())
        tree = run / "snapshots" / str(t)
        if (
            replay.receipt_hash(record) != row["receipt"]
            or not tree.is_dir()
            or fingerprint(tree) != row["source"]
        ):
            raise ValueError(f"Changed signed cutoff at release {t}")
        ticket = run / "work/tickets" / f"day-{t:02}"
        if (
            not ticket.is_dir()
            or fingerprint(ticket) != row["issued"]
            or digest(run / "trace" / f"prompt-{t}.txt") != row["prompt_sha256"]
        ):
            raise ValueError(f"Changed issued ticket at release {t}")
        if t == 5 and fingerprint(run / "handover-5") != row["workspace"]:
            raise ValueError("Changed signed R5 handover")
    trace = run / "trace"
    events = trace / f"turn-{cutoff}.jsonl"
    if (run / "snapshots" / str(cutoff)).exists() or (
        trace / f"prompt-{cutoff + 1}.txt"
    ).exists():
        raise ValueError("The interrupted release already advanced")
    pending = pending_tools(events)
    native = run / "native" / (manifest["session"] + ".jsonl")
    sessions = set()
    native_pending = {}
    with native.open("rb") as stream:
        for line in stream:
            event = json.loads(line)
            if event.get("sessionId"):
                sessions.add(event["sessionId"])
            for part in event.get("message", {}).get("content", []):
                if not isinstance(part, dict):
                    continue
                if part["type"] == "tool_use" and text_digest(part["id"]) in pending:
                    native_pending[text_digest(part["id"])] = text_digest(
                        part["input"]["command"]
                    )
                elif part["type"] == "tool_result":
                    native_pending.pop(text_digest(part["tool_use_id"]), None)
    if sessions != {manifest["session"]} or native_pending != pending:
        raise ValueError("The original native session transcript is required")
    files = sorted(trace.glob("api-*.json"))
    prefix = sum(row["requests"] for row in manifest["turns"])
    if len(files) <= prefix:
        raise ValueError("No interrupted provider invocation was recorded")
    for n, path in enumerate(files[prefix:], prefix + 1):
        call = json.loads(path.read_bytes())
        if call["n"] != n or call["turn"] != cutoff or not call.get("status"):
            raise ValueError("Incomplete provider receipt at the host interruption")
    return dict(
        partial_release=cutoff,
        previously_frozen=cutoff - 1,
        previous_calls=len(files),
        partial_release_calls=len(files) - prefix,
        original_stream_sha256=digest(events),
        previous_native=digest(native),
        pending_tool_hashes=pending,
        workspace_at_interruption=fingerprint(run / "work"),
    )
