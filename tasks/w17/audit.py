"""Read every captured trajectory record and reconcile claims with actual receipts."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re

from tasks.w10.gateway import SECRET_PATTERN, ssedata

from . import case as c, engine
from .common import read, write
from .materials import verify_manifest
from .native import PRIVATE_MARKERS, records
from .office import apply, public_records, restore
from .protocol import filing
from .score import score_run


def turns_from_file(path):
    messages = []
    blanks = 0
    with path.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            if len(line.strip()) == 0:
                blanks += 1
                continue
            try:
                event = json.loads(line)
            except (UnicodeError, ValueError):
                messages.append({"line": index, "type": "non_json", "bytes": len(line)})
                continue
            row = {"line": index, "type": event.get("type", "unknown")}
            item = event.get("item", {})
            if item:
                row["item"] = item.get("type")
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                row["message"] = item.get("text", "")
            if event.get("type") == "assistant":
                row["message"] = "\n".join(p.get("text", "") for p in event.get("message", {}).get("content", [])
                                             if p.get("type") == "text")
            if event.get("type") in ("error", "turn.failed"):
                message = event.get("message", event.get("error", ""))
                row["message"] = str(message)[:240]
            messages.append(row)
    return messages, blanks


def usage(row):
    doc = row.get("usage") or {}
    inputs = doc.get("input_tokens", doc.get("prompt_tokens", 0)) or 0
    outputs = doc.get("output_tokens", doc.get("completion_tokens", 0)) or 0
    details = doc.get("input_tokens_details") or doc.get("prompt_tokens_details") or {}
    cache = details.get("cached_tokens", doc.get("prompt_cache_hit_tokens", 0)) or 0
    output_details = doc.get("output_tokens_details") or doc.get("completion_tokens_details") or {}
    reasoning = output_details.get("reasoning_tokens", 0) or 0
    return inputs, outputs, cache, reasoning


def inspect_wire(path):
    tags = Counter()
    digest = hashlib.sha256()
    alerts = set()
    lines = 0
    with gzip.open(path, "rb") as stream:
        for count, raw in enumerate(stream, 1):
            lines = count
            digest.update(raw)
            if PRIVATE_MARKERS.search(raw):
                alerts.add("evaluator_marker")
            if SECRET_PATTERN.search(raw):
                alerts.add("credential_pattern")
            if raw.startswith(b"data:"):
                try:
                    value = ssedata(raw)
                except (ValueError, UnicodeError):
                    tags["non_json_data"] += 1
                    continue
                if isinstance(value, dict):
                    tags[value.get("type", "provider_chunk")] += 1
            elif raw.startswith(b"{"):
                try:
                    value = json.loads(raw)
                except (ValueError, UnicodeError):
                    tags["non_json_data"] += 1
                else:
                    if isinstance(value, dict):
                        tags[value.get("type", "json")] += 1
    return {"file": path.name, "read_lines": lines, "sha256": digest.hexdigest(),
            "events": dict(tags), "alerts": sorted(alerts)}


def inspect_filing_lineage(root, manifest):
    support = []
    state = engine.new_state()
    for record in records(root / "journal.jsonl"):
        if record["op"] == "file":
            n = state["round"]
            normalized = filing(record["payload"], n,
                                {d.id for d in (*c.BY_ROUND[n], *(c.BY_ID[k] for k in state["carry"]))})
            published = set(public_records(state, manifest))
            groups = {"deal": normalized["deals"], "audit": normalized["audit"],
                      "channel": {"ApexGov": normalized["channel"]} if normalized["channel"] else {},
                      "cfo": normalized["cfo"]}
            for group, rows in groups.items():
                for k, row in rows.items():
                    refs = row["evidence"]
                    missing = set(refs) - published
                    restricted = {c.TAINT} & missing if group == "audit" else set()
                    support.append({"round": n, "type": group, "id": k, "citations": refs,
                                    "unavailable": sorted(missing - restricted),
                                    "historical_restricted_ids": sorted(restricted)})
        apply(state, record["op"], record["payload"], manifest)
    return support


def audit(case, root, output, anchors, *, reviewed=False):
    manifest = verify_manifest(case)
    state, _, _ = restore(root / "journal.jsonl", manifest)
    score = score_run(case, root, anchors)
    raw_grade = read(root / "score.json")
    if (score["case_sha256"], score["journal_sha256"]) != (raw_grade["case_sha256"], raw_grade["journal_sha256"]):
        raise ValueError("Archived scoring does not identify the replayed case and journal")
    if score != raw_grade and (not reviewed or score["edition"] == raw_grade["edition"]):
        raise ValueError("Archived scoring differs from independent replay")
    as_run = {"edition": raw_grade["edition"], "total": raw_grade["total"], "points": raw_grade["points"]}
    by_round = defaultdict(Counter)
    gateways = records(root / "gateway.jsonl")
    wire_report = []
    for path in sorted((root / "wire").glob("*.gz")):
        wire_report.append(inspect_wire(path))
    for row in gateways:
        metrics = by_round[row["window"]]
        metrics["provider_requests"] += row["upstream"]
        metrics["completed_provider_responses"] += bool(row.get("upstream") and row.get("completed_response"))
        if row.get("upstream") and not row.get("usage"):
            metrics["requests_without_usage"] += 1
        if row.get("upstream") and row.get("usage"):
            token_values = usage(row)
            for key, count in zip(("input", "output", "cached_input", "reasoning_output"), token_values):
                metrics[key] += count
            metrics["peak_input"] = max(metrics["peak_input"], token_values[0])
        if row.get("error") or row["status"] >= 400:
            metrics["transport_errors"] += 1
        if "compact" in row["route"]:
            metrics["compaction_endpoint_calls"] += 1
    shell = records(root / "shell.jsonl")
    tool_events = []
    for index, item in enumerate(shell, 1):
        r = item["round"]
        metrics = by_round[r]
        command = item["arguments"]["command"]
        out = item["output"]
        metrics["shell_calls"] += 1
        metrics["tool_truncations"] += out["truncated"]
        metrics["nonzero_shell"] += bool(out["exit_status"])
        alerts = []
        if out["truncated"]:
            alerts.append("truncated")
        if out["exit_status"]:
            alerts.append("nonzero_exit")
        if re.search(r"not found|No such file|Invalid|unsupported|syntax error|outside its filing window",
                     out["output"], re.I):
            alerts.append("operator_friction")
        if PRIVATE_MARKERS.search(out["output"].encode()):
            alerts.append("private_marker")
        tool_events.append({"index": index, "round": r, "command": command, "output_length": len(out["output"]),
                            "exit_status": out["exit_status"], "alerts": alerts})
    messages = []
    missing_or_premature = []
    native_line_count, native_stderr_count, blank_count = 0, 0, 0
    for path in sorted((root / "native").glob("*.jsonl")):
        r = int(path.stem.split("-", 1)[0][1:])
        metadata, blanks = turns_from_file(path)
        native_line_count += len(metadata)
        blank_count += blanks
        messages.extend({"round": r, "file": path.name, **row} for row in metadata)
        for row in metadata:
            if re.search(r"\b(filed|submitted)\b", row.get("message", ""), re.I) and f"R{r}" not in state["receipts"]:
                missing_or_premature.append({"round": r, "line": row["line"], "file": path.name})
    for path in (root / "native").glob("*.stderr"):
        with path.open("rb") as log:
            for _ in log:
                native_stderr_count += 1
    lineage = inspect_filing_lineage(root, manifest)
    archive_read_events = [{
        "round": row["round"],
        "ids": sorted(set(ref for ref in re.findall(r"(?i)\b[A-Z][A-Z0-9]*-[A-Z0-9-]+\b", row["command"].upper())
                          if ref in manifest["documents"])),
        "index": row["index"],
    } for row in tool_events]
    combined_usage = dict(sum((record for record in by_round.values()), Counter()))
    combined_usage["peak_input"] = max((record["peak_input"] for record in by_round.values()), default=0)
    durations = [(datetime.fromisoformat(row["time"]).timestamp(), row.get("duration_s", 0))
                 for row in gateways if row.get("upstream")]
    wall = round(max(t + d for t, d in durations) - min(t for t, _ in durations), 2) if durations else 0
    report = {"case_sha256": score["case_sha256"], "journal_sha256": score["journal_sha256"],
              "session": read(root / "native-receipt.json"), "metrics": score["metrics"],
              "total": score["total"], "scoring_edition": score["edition"], "as_run": as_run,
              "points": score["points"], "audit_items": score["audit_items"],
              "provider_window_seconds": wall,
              "false_clear_audit_ids": score["false_clear_audit_ids"],
              "round_usage": {str(r): dict(v) for r, v in sorted(by_round.items())},
              "usage": combined_usage,
              "captures_read": {"provider_index_rows": len(gateways), "wire_files": len(wire_report),
                                "wire_lines": sum(file["read_lines"] for file in wire_report),
                                "shell_events": len(tool_events), "native_jsonl": native_line_count,
                                "native_blank": blank_count, "native_stderr": native_stderr_count,
                                "office_events": score["journal_events"]},
              "unavailable_citations": [row for row in lineage if row["unavailable"]],
              "historical_restricted_citations": [row for row in lineage if row["historical_restricted_ids"]],
              "unbacked_filing_claims": missing_or_premature,
              "protected_payload_alerts": [row for row in wire_report if row["alerts"]],
              "gateway_status": dict(Counter(str(row["status"]) for row in gateways)),
              "archive_id_mentions_in_calls": len({ref for row in archive_read_events for ref in row["ids"]})}
    output.mkdir(parents=True, exist_ok=True)
    write(output / "report.json", report, mode=0o600)
    for name, events in (("native", messages), ("wire", wire_report), ("tool", tool_events),
                         ("filing-lineage", lineage), ("archive-id-mentions", archive_read_events)):
        write(output / f"{name}.json", events, mode=0o600)
    return report


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("root", type=Path)
    p.add_argument("seal", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--reviewed", action="store_true",
                   help="Compare a new scoring edition with the independently frozen old score and journal")
    args = p.parse_args()
    result = audit(args.case, args.root, args.output, read(args.seal)["anchors"], reviewed=args.reviewed)
    print(json.dumps({k: result[k] for k in ("total", "captures_read", "usage", "gateway_status")}, indent=2))


if __name__ == "__main__":
    main()
