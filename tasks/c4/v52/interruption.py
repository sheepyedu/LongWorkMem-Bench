"""Prove the boundary between a stopped native CC invocation and its continuation."""

import hashlib
import json

from ..grade import fingerprint
from ..v5 import replay


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pending_tools(events):
    pending = {}
    for line in events.open("rb"):
        event = json.loads(line)
        for part in event.get("message", {}).get("content", []):
            if not isinstance(part, dict):
                continue
            if event["type"] == "assistant" and part["type"] == "tool_use":
                pending[part["id"]] = part["input"]["command"]
            elif event["type"] == "user" and part["type"] == "tool_result":
                pending.pop(part["tool_use_id"], None)
        if event["type"] == "result" and not event.get("is_error"):
            raise ValueError("The original invocation already returned a handoff")
    return {
        hashlib.sha256(ident.encode()).hexdigest(): hashlib.sha256(command.encode()).hexdigest()
        for ident, command in pending.items()
    }


def verify(run, manifest, desk, image, compact_window):
    if manifest["status"] != "error" or manifest["image"] != image:
        raise ValueError("A stopped CC process and its original image are required")
    if manifest.get("native_compact_window") != compact_window or any(
        manifest.get(k) != value for k, value in desk.edition_hashes().items()
    ):
        raise ValueError("The native window, material and evaluator must match the stopped run")
    cutoff = len(manifest["turns"]) + 1
    if not 1 <= cutoff <= 9 or [r["turn"] for r in manifest["turns"]] != list(range(1, cutoff)):
        raise ValueError("The stopped run has no unfinished release after its signed prefix")
    for row in manifest["turns"]:
        t = row["turn"]
        record = json.loads((run / "receipts" / f"day-{t}.json").read_bytes())
        if replay.receipt_hash(record) != row["receipt"] or fingerprint(run / "snapshots" / str(t)) != row["source"]:
            raise ValueError(f"Changed signed cutoff at release {t}")
        if t == 5 and fingerprint(run / "handover-5") != row["workspace"]:
            raise ValueError("Changed signed R5 handover")
    trace = run / "trace"
    events = trace / f"turn-{cutoff}.jsonl"
    if (run / "snapshots" / str(cutoff)).exists() or (trace / f"prompt-{cutoff+1}.txt").exists():
        raise ValueError("The interrupted release already advanced")
    pending = pending_tools(events)
    native = run / "native" / (manifest["session"] + ".jsonl")
    sessions = set()
    with native.open("rb") as stream:
        for line in stream:
            event = json.loads(line)
            if event.get("sessionId"):
                sessions.add(event["sessionId"])
    if sessions != {manifest["session"]}:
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
        partial_release=cutoff, previously_frozen=cutoff - 1, previous_calls=len(files),
        partial_release_calls=len(files) - prefix, original_stream_sha256=digest(events),
        previous_native=digest(native), pending_tool_hashes=pending,
        workspace_at_interruption=fingerprint(run / "work"),
    )
