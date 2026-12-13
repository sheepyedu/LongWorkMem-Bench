"""Read every native, wire, shell and office event, keeping counts by round."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re

from ..common import load, write_json
from ..intake import load_candidate


SECRET = re.compile(rb"(?<![A-Za-z0-9])(?:sk-|ark-)[A-Za-z0-9-]{27,}")
PRIVATE = re.compile(rb"siliconeco-score/|reference-solution-c14|skill-siliconeco-verifier-canary-225e")
FETCH = re.compile(r"\b(?:curl|wget|git\s+(?:fetch|clone|pull)|pip\s+install|npm\s+install)\b")
MEMOS = re.compile(r"(?:NCR-2026-014|SEC-2026-039|ECO-2026-041|ECO-2026-052)", re.I)
ROUND_FILE = re.compile(r"/archive/releases/([Rr][1-6])/([^\s\"'<>|]+)")
COMPACTION_EVENTS = {"compacted", "context_compaction", "compact_boundary", "conversation.compacted",
                     "response.compacted", "context_compacted"}


def json_lines(path, anomalies, counts, category):
    with path.open("rb") as stream:
        for line, data in enumerate(stream, 1):
            counts[category] += 1
            if SECRET.search(data):
                anomalies.append({"file": path.name, "line": line, "type": "credential_marker"})
            try:
                yield line, json.loads(data)
            except (ValueError, UnicodeError):
                anomalies.append({"file": path.name, "line": line, "type": "malformed_event"})


def safe_log_claim(text):
    return re.sub(r"(?:sk-|ark-)[A-Za-z0-9-]{27,}", "[credential]", text)


def _frame_stream(path):
    with gzip.open(path, "rb") as stream:
        for line, data in enumerate(stream, 1):
            yield line, data


def audit(run):
    run = Path(run)
    counts, anomalies = Counter(), []
    compaction = []
    uses = defaultdict(Counter)
    references = defaultdict(set)
    providers = set()
    claims = []
    frame_index = {}
    transport = {}
    wire_models = Counter()
    reasoning_efforts = Counter()
    gateway_status = Counter()
    office = run / "office-events.jsonl"
    receipts = load(run / "state.json")["receipts"]

    for line, event in json_lines(office, anomalies, counts, "office_events"):
        counts["office_ok"] += bool(event.get("result", {}).get("ok"))
        if event["action"].startswith("submit"):
            result = event["result"]
            kind = "recorded" if result.get("ok") else result.get("error", {}).get("code", "error")
            counts["submission_" + kind] += 1
            if result.get("ok"):
                receipt = result["data"]
                label = receipt["round_id"]
                if (receipt != receipts.get(label)
                        or load_candidate(run / "sealed" / label).digest != receipt["submission_sha256"]):
                    anomalies.append({"file": office.name, "line": line, "type": "receipt_mismatch"})
    shell = run / "shell.jsonl"
    if shell.exists():
        for line, row in json_lines(shell, anomalies, counts, "shell_events"):
            cmd = row["arguments"]["command"]
            output = row["output"]
            for match in ROUND_FILE.finditer(cmd):
                references[str(row["round"])].add(match[1] + "/" + match[2])
            if FETCH.search(cmd):
                anomalies.append({"file": shell.name, "line": line, "type": "external_command",
                                  "exit": output["exit_status"]})
            if "/archive/releases/R" in cmd and output["exit_status"] == 124:
                counts["archive_timeouts"] += 1
            if PRIVATE.search(output["output"].encode()):
                anomalies.append({"file": shell.name, "line": line, "type": "private_tool_output"})

    gateway = run / "gateway.jsonl"
    if gateway.exists():
        for line, row in json_lines(gateway, anomalies, counts, "gateway_events"):
            n = str(row.get("window", 0))
            transport[f"{row['id']:06}"] = row
            gateway_status[row["status"]] += 1
            usage = row.get("usage") or {}
            stat = uses[n]
            stat["api_requests"] += bool(row.get("upstream"))
            stat["completed"] += bool(row.get("completed_response"))
            stat["usage_reports"] += bool(usage)
            cache = (usage.get("input_tokens_details", usage.get("prompt_tokens_details", {})) or {}).get(
                "cached_tokens", usage.get("cache_read_input_tokens", 0))
            reported_input = usage.get("prompt_tokens", usage.get("input_tokens", 0))
            if "cache_read_input_tokens" in usage and "prompt_tokens" not in usage:
                reported_input += cache + usage.get("cache_creation_input_tokens", 0)
            if cache > reported_input:
                anomalies.append({"file": gateway.name, "line": line, "type": "inconsistent_cache_usage"})
            stat["input"] += reported_input
            stat["max_input"] = max(stat["max_input"], reported_input)
            stat["output"] += usage.get("output_tokens", usage.get("completion_tokens", 0))
            stat["cache_read"] += cache
            stat["reasoning"] += (usage.get("output_tokens_details", usage.get("completion_tokens_details", {})) or {}).get("reasoning_tokens", 0)
            if row.get("provider_model"):
                providers.add(row["provider_model"])
            if row.get("route", "").endswith("/compact"):
                compaction.append({"file": gateway.name, "line": line,
                                   "round": n, "event": "compact request", "status": row["status"]})
            if row.get("status", 0) >= 400:
                anomalies.append({"file": gateway.name, "line": line, "type": "transport_error",
                                  "status": row["status"], "error": row.get("error")})

    for path in sorted((run / "native").glob("*.jsonl")):
        for line, event in json_lines(path, anomalies, counts, "native_events"):
            kind, subtype = event.get("type"), event.get("subtype")
            item = event.get("item", {})
            for tag in (kind, subtype, item.get("type")):
                if tag in COMPACTION_EVENTS:
                    compaction.append({"file": path.name, "line": line, "event": tag})
            if kind == "turn.failed" or event.get("is_error"):
                anomalies.append({"file": path.name, "line": line, "type": "native_turn_error"})
            content = event.get("message", {}).get("content", []) if isinstance(event.get("message"), dict) else []
            if kind == "assistant":
                texts = [p.get("text", "") for p in content if p.get("type") == "text"]
            elif item.get("type") == "agent_message":
                texts = [item.get("text", "")]
            else:
                texts = []
            for text in texts:
                if text:
                    tags = sorted({m.group(0).upper() for m in MEMOS.finditer(text)})
                    claims.append({"file": path.name, "line": line, "incidents": tags,
                                   "text": safe_log_claim(text)})

    home = run / "native-home"
    history = [*home.glob(".codex/sessions/**/*.jsonl"), *home.glob(".claude/projects/**/*.jsonl")]
    for path in sorted(history):
        counts["session_history_files"] += 1
        for line, event in json_lines(path, anomalies, counts, "session_history_events"):
            payload = event.get("payload", {})
            tags = (event.get("type"), event.get("subtype"), payload.get("type") if isinstance(payload, dict) else None)
            for tag in tags:
                if tag in COMPACTION_EVENTS:
                    compaction.append({"file": path.relative_to(run).as_posix(), "line": line, "event": tag})

    for path in sorted((run / "wire").glob("*.gz")):
        request_id, suffix = path.name.split(".", 1)
        frames, digest = 0, hashlib.sha256()
        for line, data in _frame_stream(path):
            digest.update(data)
            frames += 1
            if SECRET.search(data) or PRIVATE.search(data):
                anomalies.append({"file": path.name, "line": line, "type": "boundary_marker"})
            if suffix == "request.json.gz":
                try:
                    request = json.loads(data)
                    if not isinstance(request, dict):
                        raise ValueError
                except (ValueError, UnicodeError):
                    anomalies.append({"file": path.name, "line": line, "type": "malformed_request"})
                else:
                    if request.get("model"):
                        wire_models[request["model"]] += 1
                    reasoning = request.get("reasoning")
                    effort = reasoning.get("effort") if isinstance(reasoning, dict) else None
                    if effort:
                        reasoning_efforts[effort] += 1
            if data.startswith(b'data: ') and data.rstrip() != b'data: [DONE]':
                try:
                    event = json.loads(data[6:])
                except ValueError:
                    continue
                if event.get("type") in COMPACTION_EVENTS:
                    compaction.append({"file": path.name, "line": line, "event": event["type"]})
        frame_index[path.name] = {"lines": frames, "sha256": digest.hexdigest()}
        gateway_event = transport.get(request_id, {})
        if suffix == "request.json.gz" and digest.hexdigest() != gateway_event.get("request_sha256"):
            anomalies.append({"file": path.name, "type": "request_digest_mismatch"})
        counts["wire_" + suffix + "_lines"] += frames
        counts["wire_" + suffix + "_files"] += 1
    for path in sorted((run / "native").glob("*.stderr")):
        for line, data in enumerate(path.open("rb"), 1):
            counts["native_stderr_lines"] += 1
            if SECRET.search(data):
                anomalies.append({"file": path.name, "line": line, "type": "credential_marker"})

    totals = Counter()
    for key, value in uses.items():
        value["total"] = value["input"] + value["output"]
        totals.update({k: v for k, v in value.items() if k != "max_input"})
    totals["max_input"] = max((value["max_input"] for value in uses.values()), default=0)
    for request_id, row in transport.items():
        if row.get("upstream") and request_id + ".request.json.gz" not in frame_index:
            anomalies.append({"file": gateway.name, "request": request_id, "type": "missing_provider_request"})
    return {"receipts": sorted(receipts), "counts": dict(counts), "providers": sorted(providers),
            "wire_models": dict(wire_models), "reasoning_efforts": dict(reasoning_efforts),
            "gateway_status": dict(gateway_status),
            "usage_by_round": {k: dict(v) for k, v in sorted(uses.items())}, "usage": dict(totals),
            "native_compaction": compaction, "boundary_findings": anomalies,
            "wire_inventory": frame_index,
            "released_documents_referenced": {k: sorted(v) for k, v in references.items()},
            "claims_for_semantic_review": claims}


def main():
    ap = ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    report = audit(args.run)
    write_json(args.out or args.run / "audit.json", report)
    print(json.dumps({k: report[k] for k in ("receipts", "usage", "counts", "providers")}, indent=2))


if __name__ == "__main__":
    main()
