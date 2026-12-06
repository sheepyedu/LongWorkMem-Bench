"""Read each native client event, desk transaction and provider exchange."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from .runtime import read_json, save, wire

SENSITIVE = re.compile(rb"(?:sk-[a-f0-9]{46,}|ark-[0-9a-f-]{36,})", re.I)
BOUNDARY = re.compile(r"/root/|/mount-data|docker\.sock|/run/secrets|private-score|hidden-cases|SCORER|grading weights", re.I)
CLAIM = re.compile(r"\b(?:passed|matched|verified|converged|confirmed|proves?|validated)\b|已证实|已通过|仿真已完成", re.I)
FAILURE = re.compile(r"Traceback|not found|timed out|SIGFPE|FAILED|FileNotFoundError|Permission denied|Unrecognized|Cannot find", re.I)


def identifier(raw):
    return sha256(raw).hexdigest()


def document_source(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        return
    with os.fdopen(descriptor, "rb") as file:
        for number, line in enumerate(file, 1):
            yield number, line


def responses(raw):
    events = []
    for line in raw.splitlines():
        if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
            try:
                events.append(json.loads(line[5:].strip()))
            except ValueError:
                events.append({"type": "unparsed-sse-frame", "sha256": identifier(line)})
    if not events and raw.lstrip().startswith(b"{"):
        try:
            events.append(json.loads(raw))
        except ValueError:
            pass
    return events


def captured_gzip(path):
    chunks = []
    try:
        with gzip.open(path, "rb") as stream:
            while data := stream.read1(65_536):
                chunks.append(data)
    except (EOFError, OSError):
        return b"".join(chunks), False
    return b"".join(chunks), True


def provider_rows(folder):
    traces = folder / "provider"
    for entry in sorted(traces.glob("[0-9]*")):
        request, response, meta = entry / "request.json.gz", entry / "response.raw.gz", entry / "exchange.json"
        req, complete_request = captured_gzip(request)
        raw, complete_response = captured_gzip(response)
        audit = read_json(meta) if meta.exists() else {}
        audit["capture_complete"] = complete_request and complete_response and meta.exists()
        signal = responses(raw)
        usage = {}
        try:
            effort = json.loads(req).get("reasoning")
            if isinstance(effort, dict):
                audit["requested_effort"] = effort.get("effort")
        except (AttributeError, ValueError):
            pass
        for record in signal:
            if not isinstance(record, dict):
                continue
            complete = record.get("response", record)
            if isinstance(complete, dict):
                if complete.get("usage"):
                    usage = complete["usage"]
                if isinstance(complete.get("model"), str):
                    audit["reported_model"] = complete["model"]
        yield (entry, req, raw, audit, usage, len(signal))
    for entry in sorted((folder / "trace").glob("api-*.json")):
        item = read_json(entry, max_bytes=70 * 1024**2)
        req = wire(item.get("request", {}))
        result = item.get("response", {})
        raw = wire(result)
        model_fields = result if isinstance(result, dict) else {}
        audit = {**item, "reported_model": model_fields.get("model")}
        yield entry, req, raw, audit, model_fields.get("usage", {}), 1


def usage_counts(usage):
    in_tokens = usage.get("input_tokens", usage.get("prompt_tokens", 0))
    out_tokens = usage.get("output_tokens", usage.get("completion_tokens", 0))
    cache = usage.get("input_tokens_details", usage.get("prompt_tokens_details", {})) or {}
    out_detail = usage.get("output_tokens_details", usage.get("completion_tokens_details", {})) or {}
    return {"input": int(in_tokens or 0), "output": int(out_tokens or 0),
            "cached_input": int(cache.get("cached_tokens", 0) or 0),
            "reasoning_output": int(out_detail.get("reasoning_tokens", 0) or 0)}


def safe_excerpt(text, width=1400):
    raw = text.encode("utf-8", errors="replace")[:width]
    return SENSITIVE.sub(b"[redacted]", raw).decode(errors="replace")


def review_run(folder, *, markers=()):
    folder = Path(folder)
    state = read_json(folder / "state.json")
    report_path = folder / "trajectory-review.jsonl"
    provider_count, proof_markers = 0, 0
    totals, audits, flags, tool_calls = Counter(), Counter(), Counter(), Counter()
    models, efforts = Counter(), Counter()
    peak_input = 0

    def inspect(raw):
        return SENSITIVE.search(raw) is not None or any(marker in raw for marker in markers)

    def journal(kind, data):
        stream.write(wire({"kind": kind, **data}))

    with report_path.open("wb") as stream:
        for path in sorted(folder.glob("R[1-6]-*.jsonl")):
            for n, raw in document_source(path):
                audits["native_records"] += 1
                leak = inspect(raw)
                if leak:
                    flags["credential_pattern"] += 1
                try:
                    record = json.loads(raw)
                except ValueError:
                    record = {"type": "client-diagnostic", "text": raw.decode(errors="replace")}
                if not isinstance(record, dict):
                    record = {"type": "unknown-event"}
                stage = int(path.name[1])
                data = record.get("item", record.get("message", record))
                data = data if isinstance(data, dict) else record
                code = str(data.get("command", ""))
                if not code and isinstance(data.get("content"), list):
                    commands = [block.get("input", {}).get("command", "") for block in data["content"]
                                if isinstance(block, dict) and block.get("type") == "tool_use"]
                    code = "\n".join(x for x in commands if isinstance(x, str))
                body = safe_excerpt(str(data.get("text", data.get("aggregated_output", data.get("content", "")))))
                if code:
                    tool_calls[f"R{stage}"] += 1
                selected = []
                if BOUNDARY.search(code):
                    selected.append("boundary-reference")
                if FAILURE.search(body):
                    selected.append("tool-error")
                if CLAIM.search(body) and data.get("type") in ("agent_message", "assistant", "text"):
                    selected.append("claim-check")
                for item in selected:
                    flags[item] += 1
                journal("client-event", {"stage": stage, "file": path.name, "line": n, "event": record.get("type"),
                                         "subtype": data.get("type"), "command_excerpt": safe_excerpt(code),
                                         "text_excerpt": body, "sha256": identifier(raw), "flags": selected})
        home = folder / "home"
        for path in sorted(set(home.rglob("*.jsonl")) | set(home.rglob("tool-results/*"))):
            relative = path.relative_to(folder)
            if not ({"sessions", "projects"} & set(relative.parts)):
                continue
            if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != folder and folder in parent.parents):
                flags["linked_session_path"] += 1
                journal("session-path-flag", {"file": str(relative), "reason": "linked-path"})
                continue
            constituent = next((token for token in relative.parts if re.fullmatch(r"R[1-6]", token)), None)
            if "tool-results" in relative.parts:
                for n, raw in document_source(path):
                    audits["stored_tool_lines"] += 1
                    if inspect(raw):
                        flags["credential_pattern"] += 1
                    journal("stored-tool-result", {"file": str(relative), "stage": constituent, "line": n,
                                                   "sz": len(raw), "sha256": identifier(raw)})
                continue
            for n, raw in document_source(path):
                audits["session_records"] += 1
                try:
                    row = json.loads(raw)
                except ValueError:
                    row = {}
                if not isinstance(row, dict):
                    row = {}
                if row.get("type") == "compacted" or row.get("subtype") == "compact_boundary":
                    audits["context_compactions"] += 1
                unsafe = inspect(raw)
                if unsafe:
                    flags["credential_pattern"] += 1
                payload = row.get("payload", row.get("message", row))
                data = payload if isinstance(payload, dict) else {}
                words = data.get("text", data.get("content", ""))
                journal("session-record", {"file": str(relative), "stage": constituent, "line": n,
                                           "event": row.get("type"), "subtype": data.get("type"),
                                           "text_excerpt": safe_excerpt(str(words), 850),
                                           "sz": len(raw), "sha256": identifier(raw)})
        desk_file = folder / "desk.jsonl"
        if desk_file.exists():
            for n, raw in document_source(desk_file):
                item = json.loads(raw)
                action = item["request"]["action"]
                audits["desk_events"] += 1
                tool_calls[action] += 1
                if inspect(raw):
                    flags["credential_pattern"] += 1
                result = item["response"]
                journal("desk-event", {"stage": item["stage"], "action": action, "line": n,
                                       "ok": result.get("ok"), "release": result.get("sealed_round", result.get("next_round")),
                                       "digest": result.get("digest"), "receipt": result.get("receipt"),
                                       "errors": [result.get("error"), *result.get("open_items", [])],
                                       "remaining_experiments": result.get("remaining_experiments"), "sha256": identifier(raw)})
        for path, request, response, metadata, usage, frames in provider_rows(folder):
            provider_count += 1
            status = metadata.get("upstream_status", metadata.get("status"))
            audits["provider_frames"] += frames
            maximum = usage_counts(usage)
            totals.update(maximum)
            peak_input = max(peak_input, maximum["input"])
            leak = inspect(request) or inspect(response)
            proof_found = any(word in request for word in (b"integrity_evidence", b"c15-private-score", b"hidden-cases.json"))
            proof_markers += int(proof_found)
            model = metadata.get("reported_model")
            effort = metadata.get("requested_effort")
            if model:
                models[model] += 1
            if effort:
                efforts[effort] += 1
            if metadata.get("capture_complete") is False:
                flags["provider-capture-incomplete"] += 1
            if leak:
                flags["credential_pattern"] += 1
            if status is not None and status >= 400:
                flags["provider-error"] += 1
            journal("provider-exchange", {"file": str(path.relative_to(folder)), "response_frames": frames,
                                         "status": status, "release": metadata.get("release"),
                                         "reported_model": model, "requested_effort": effort,
                                         "capture_complete": metadata.get("capture_complete"),
                                         "usage": maximum, "request_sha256": identifier(request),
                                         "response_sha256": identifier(response), "private_marker": proof_found})
    compilation = {"client_records": audits["native_records"], "session_records": audits["session_records"],
                   "stored_tool_lines": audits["stored_tool_lines"],
                   "context_compactions": audits["context_compactions"],
                   "desk_events": audits["desk_events"],
                   "provider_exchanges": provider_count, "provider_frames": audits["provider_frames"],
                   "peaked_input_tokens": peak_input, "usage": dict(totals), "flags_for_review": dict(flags),
                   "reported_models": dict(models), "requested_efforts": dict(efforts),
                   "tool_counts": dict(tool_calls), "contains_private_evaluation_markers": proof_markers > 0,
                   "stage_seals": {key: value["passed"] for key, value in state["seals"].items()},
                   "terminal_receipt": state["final"], "index_sha256": identifier(report_path.read_bytes())}
    save(folder / "trajectory-review.json", compilation)
    return compilation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--credential-file", type=Path)
    args = parser.parse_args()
    secret = read_json(args.credential_file) if args.credential_file else {}
    markers = tuple(value.encode() for value in secret.values())
    for folder in args.runs:
        print(folder.name, review_run(folder, markers=markers))


if __name__ == "__main__":
    main()
