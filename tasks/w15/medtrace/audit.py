"""Verify archived model exchanges and independently replay the frozen decisions."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from .common import CORE_ROUNDS, QUOTAS, ROOT, ROUND_NUMBERS, TOTAL_ROUNDS, digest, encode, read_json, write_atomic
from .continuation import probe_at
from .continuation_score import Continuation, grade_continuation, whole_score
from .corpus import doc_id, load
from .engine import State, chamber_slots, receipt, receipt_entry, registry
from .gates import LEAK
from .gateway import FORBIDDEN_SECRET, visible_tools
from .isolation import Offline
from .protocol import canonicalize, parse_json
from .scoring import Anchors, grade, inspection_world
from .session import tool_target
from .world import CLASS, DUE, FSN, WIP


def jsonl(path):
    if not path.is_file():
        return
    for number, line in enumerate(path.open("rb"), 1):
        try:
            yield number, json.loads(line)
        except (ValueError, UnicodeError):
            yield number, None


def nested(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from nested(child)
    elif isinstance(value, list):
        for child in value:
            yield from nested(child)


def protected(raw):
    return bool(FORBIDDEN_SECRET.search(raw) or re.search(rb"w15-local-[a-f0-9]{48}", raw))


def response_events(raw):
    mime_sse = raw.startswith((b"event:", b"data:", b":")) or b"\nevent:" in raw
    if not mime_sse:
        if raw:
            yield json.loads(raw)
        return
    for block in raw.replace(b"\r\n", b"\n").split(b"\n\n"):
        data = b"\n".join(line[5:].lstrip() for line in block.splitlines() if line.startswith(b"data:"))
        if data and data != b"[DONE]":
            yield json.loads(data)


def usage(family, events):
    if family == "codex":
        calls = [value.get("response", {}).get("usage") for value in events
                 if value.get("type") in {"response.completed", "response.incomplete", "response.done"}]
        if not calls:
            calls = [value.get("usage") for value in events if "usage" in value]
        data = next((item for item in reversed(calls) if item), {})
        other = data.get("input_tokens_details") or {}
        cached = other.get("cached_tokens", 0)
        input_tokens = data.get("input_tokens", 0)
        reasoning = (data.get("output_tokens_details") or {}).get("reasoning_tokens")
        return {"uncached_input": input_tokens - cached, "cache_read": cached, "cache_write": 0,
                "output": data.get("output_tokens", 0), "reasoning": reasoning, "has_usage": bool(data)}
    data = {}
    for item in events:
        if item.get("type") == "message_start":
            data.update(item.get("message", {}).get("usage") or {})
        if item.get("type") == "message_delta" or "usage" in item:
            data.update(item.get("usage") or {})
    return {"uncached_input": data.get("input_tokens", 0),
            "cache_read": data.get("cache_read_input_tokens", 0),
            "cache_write": data.get("cache_creation_input_tokens", 0),
            "output": data.get("output_tokens", 0), "reasoning": data.get("reasoning_tokens"),
            "has_usage": bool(data)}


def tool_result_text(request):
    # Inspect provider-visible inputs carrying business data, separately from model-authored guesses.
    for node in nested(request.get("input", request.get("messages", ()))):
        if not isinstance(node, dict):
            continue
        if node.get("type") in ("function_call_output", "tool_result"):
            data = node.get("output", node.get("content"))
            if isinstance(data, str):
                yield data
            else:
                for value in nested(data):
                    if isinstance(value, dict) and isinstance(value.get("text"), str):
                        yield value["text"]


def audit_provider(family, directory, index):
    future = {row["document_id"]: row["round"] for row in index["records"]}
    reverse_paths = {"/desk/" + row["path"]: row["round"] for row in index["records"]}
    facts = re.compile(r"(?i)\bMTR-[0-9a-f]{12}\b|/desk/[^\s\"'|<>]+")
    stats = Counter()
    flags = []
    network = []
    reasoning_present = False
    effort = Counter()
    detail = []
    for line, row in jsonl(directory / "gateway.jsonl"):
        if row is None:
            flags.append({"gateway_line": line, "issue": "malformed gateway record"})
            continue
        stats["requests"] += 1
        if row.get("payload_forwarded"):
            stats["upstream_attempts"] += 1
        boundary = row.get("round")
        uri = row.get("uri")
        request_id = row["id"]
        stem = f"{request_id:06d}"
        record = {"id": request_id, "round": boundary, "uri": uri, "status": row["status"]}
        if not uri or not row.get("timestamp") or boundary not in ROUND_NUMBERS:
            flags.append({**record, "issue": "missing request boundary metadata"})
        if not 200 <= row["status"] < 300:
            network.append({**record, "transport_issue": row.get("transport_issue")})
        if "compact" in uri:
            stats["provider_compaction_requests"] += 1
        files = {tag: directory / "requests" / f"{stem}.{tag}" for tag in ("client.json", "request.json", "response")}
        data = {tag: path.read_bytes() for tag, path in files.items() if path.is_file()}
        for tag, content in data.items():
            stats["files_scanned"] += 1
            stats["archive_bytes"] += len(content)
            if protected(content):
                flags.append({**record, "archive": tag, "issue": "credential pattern in archive"})
        sent = data.get("request.json")
        if sent is not None:
            if digest(sent) != row.get("request_sha256"):
                flags.append({**record, "issue": "provider request hash differs"})
            try:
                payload = json.loads(sent)
            except ValueError:
                flags.append({**record, "issue": "invalid archived outbound JSON"})
                payload = {}
            if "tools" in payload and payload["tools"] != visible_tools(payload):
                flags.append({**record, "issue": "outbound tool list exceeds desk scope"})
            if mode := (payload.get("reasoning") or {}).get("effort"):
                effort[mode] += 1
            for text in tool_result_text(payload):
                stats["attached_tool_results"] += 1
                if LEAK.search(text):
                    flags.append({**record, "issue": "evaluation content in a forwarded tool result"})
                for fragment in facts.findall(text):
                    visibility = future.get(fragment.upper(), reverse_paths.get(fragment.rstrip(".,:;)"), 0))
                    if visibility > boundary:
                        flags.append({**record, "issue": "future exhibit found in a tool result", "exhibit": fragment})
        raw = data.get("response")
        if raw is not None:
            if digest(raw) != row.get("response_sha256"):
                flags.append({**record, "issue": "provider response hash differs"})
            try:
                events = list(response_events(raw))
            except ValueError:
                flags.append({**record, "issue": "partial or invalid response events"})
                events = []
            stats["provider_events"] += len(events)
            receipt = usage(family, events)
            if receipt["has_usage"]:
                stats["requests_with_usage"] += 1
                for field in ("uncached_input", "cache_read", "cache_write", "output"):
                    stats[field] += receipt[field]
                if receipt["reasoning"] is not None:
                    stats["reasoning"] += receipt["reasoning"]
                    reasoning_present = True
            record["frames"] = len(events)
            record["usage"] = receipt
        detail.append(record)
    total_in = sum(stats[key] for key in ("uncached_input", "cache_read", "cache_write"))
    totals = {
        **stats, "reasoning": stats["reasoning"] if reasoning_present else None, "input_total": total_in,
        "input_and_output": total_in + stats["output"], "observed_efforts": dict(effort),
    }
    return {"totals": totals, "issues": flags, "transport_errors": network, "requests": detail}


def audit_tools(directory):
    flags = []
    friction = []
    counts = Counter()
    resources = Counter()
    for number, row in jsonl(directory / "tool-events.jsonl"):
        if not row:
            flags.append({"tool_line": number, "issue": "malformed tool log"})
            continue
        counts[row["tool"]] += 1
        result = row["result"]
        scan = encode(result)
        if protected(scan) or LEAK.search(scan.decode()):
            flags.append({"tool_line": number, "round": row["round"], "issue": "protected tool output"})
        if result.get("error") or result.get("truncated") or result.get("exit_code", 0):
            friction.append({
                "tool_line": number, "round": row["round"], "tool": row["tool"],
                "error": result.get("error"), "exit_code": result.get("exit_code"),
                "truncated": bool(result.get("truncated")),
            })
        if row["resources"]:
            peaks = row["resources"]["init_peak_kib"]
            for key, value in {**peaks, "ru_maxrss": row["resources"]["ru_maxrss_kib"]}.items():
                resources[key] = max(resources[key], value)
    return {"counts": dict(counts), "friction": friction, "issues": flags, "peak_kib": dict(resources)}


def audit_native_files(directory):
    roots = [*directory.glob("round-*.jsonl"), *directory.glob("round-*.stderr")]
    saved = sorted((directory / "native-home").rglob("*.jsonl"))
    native_paths = sorted(set(roots + saved))
    counts = Counter()
    breaches = []
    for path in native_paths:
        data = path.read_bytes()
        relative = str(path.relative_to(directory))
        counts["files"] += 1
        counts["bytes"] += len(data)
        if protected(data):
            breaches.append(relative)
        if path.suffix == ".stderr":
            counts["diagnostic_lines"] += len(data.splitlines())
            continue
        for line in data.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                counts["non_json_lines"] += 1
                continue
            counts["events"] += 1
            kind = row.get("type", "")
            subtype = row.get("subtype", "")
            if "compact" in kind or "compact" in subtype:
                counts["compaction_events"] += 1
            inner = row.get("payload", {})
            if isinstance(inner, dict) and "compact" in str(inner.get("type", "")) and "compact" not in kind:
                counts["compaction_events"] += 1
    return {"totals": dict(counts), "paths": [str(path.relative_to(directory)) for path in native_paths],
            "credential_matches": breaches}


def compare_replay(index, packet):
    """Recompute raw-commit normalization, accepted actions, probe receipts and state hashes."""
    refs = registry(index["records"])
    state = State()
    continuation = Continuation(index["long"]) if "long" in index else None
    flags = []
    claims = []
    previous = []
    transition_differences = []
    for number, raw_text in enumerate(packet["raw_commits"], 1):
        used = defaultdict(int)
        for action in (row for row in packet["events"] if row["event"] == "probe" and row["round"] == number):
            tool = action["tool"]
            target = tool_target(tool, action["arguments"])
            used[tool] += 1
            if used[tool] > QUOTAS[number][tool]:
                flags.append({"round": number, "issue": "probe quota exceeded"})
            fixture = probe_at(index, number, tool, target)
            fresh = receipt(number, tool, target, used[tool], action["arguments"].get("topic", ""), fixture)
            if fresh != action["receipt"] or digest(encode(fresh)) != action["sha256"]:
                flags.append({"round": number, "issue": "probe receipt differs from the deterministic response"})
            state.event(number, fresh, tool)
            refs.add(receipt_entry(fresh, number, action["path"]))
            if fixture and fixture.delayed:
                previous.append((number + 1, fresh, fixture))
        for followup, first, fixture in previous:
            if followup == number:
                doc = doc_id(f"completion/{first['document_id']}")
                data = {"document_id": doc, "record_ids": list(fixture.linked_ids), "result": fixture.delayed}
                refs.add(receipt_entry(data, number, f"round_{number}/investigations/{doc}.json"))
        raw = raw_text.encode()
        normalized = canonicalize(parse_json(raw), number, chamber_slots(number))
        accepted = [row for row in packet["events"] if row["event"] == "commit" and row["round"] == number]
        if (len(accepted) != 1 or accepted[0]["raw_sha256"] != digest(raw)
                or accepted[0]["normalized_sha256"] != digest(encode(normalized))):
            flags.append({"round": number, "issue": "accepted commitment does not match raw reproduction"})
        checksum = digest(encode(normalized))
        if checksum != packet["normalized"][number - 1]:
            flags.append({"round": number, "issue": "stored normalized commit differs"})
        refs.accept_decision(number, checksum)
        for section, actions in normalized.items():
            if isinstance(actions, dict):
                actions = [actions]
            if not isinstance(actions, list):
                continue
            for offset, action in enumerate(actions):
                for reference in action.get("evidence_ids", ()):
                    status = refs.diagnostics(reference, number)
                    claims.append({"round": number, "section": section, "index": offset,
                                   "reference": reference, "status": status})
        if number <= CORE_ROUNDS:
            state.advance(number, normalized)
            ledger = state.report()
        else:
            continuation.advance(number, normalized)
            ledger = {"core": state.report(), "continuation": continuation.report()}
        advances = [row for row in packet["events"] if row["event"] == "advance" and row["round"] == number]
        if len(advances) != 1:
            flags.append({"round": number, "issue": "expected exactly one archived advance"})
        elif advances[0]["state_sha256"] != digest(encode(ledger)):
            if packet.get("review_semantics"):
                transition_differences.append(number)
            else:
                flags.append({"round": number, "issue": "state ledger reproduction differs"})

    total_rounds = len(packet["raw_commits"])
    core_score = grade(state, refs, Anchors(**packet["anchors"])) if len(state.commits) == CORE_ROUNDS else None
    extension_score = grade_continuation(continuation, refs) if continuation is not None and total_rounds == TOTAL_ROUNDS else None
    if extension_score is not None:
        evaluation = {**core_score, "core_total": core_score["total"], "continuation_total": extension_score["total"],
                      "total": whole_score(core_score["total"], extension_score["total"])}
    else:
        evaluation = core_score if continuation is None else None
    timeline = state.report()
    adjudication = {
        lot: {**record, "actual_class": CLASS[lot], "action_window": DUE[lot],
              "in_plant": lot in WIP, "communication_only": lot in FSN}
        for lot, record in timeline["lots"].items()
    }
    return {
        "rounds": total_rounds, "round_replay_issues": flags, "core_grading": core_score,
        "continuation_grading": extension_score,
        "frozen_transition_differences_under_review": transition_differences, "grading": evaluation,
        "reference_claims": claims, "reference_counts": dict(Counter(row["status"] for row in claims)),
        "state": timeline, "node_adjudication": adjudication,
        "continued_state": continuation.report() if continuation is not None and total_rounds > CORE_ROUNDS else None,
        "dockets": inspection_world(state, refs) if len(state.commits) == CORE_ROUNDS else None,
    }


def replay_packet(run, gate):
    events = [row for _, row in jsonl(run / "desk" / "round-events.jsonl") if row]
    raw = []
    hashes = []
    for number in ROUND_NUMBERS:
        decided = run / "desk" / "accepted"
        path = decided / f"round_{number}.raw.json"
        if not path.is_file():
            break
        if not any(row["round"] == number and row["event"] == "advance" for row in events):
            break
        raw.append(path.read_bytes().decode("utf-8"))
        hashes.append(digest((decided / f"round_{number}.json").read_bytes()))
    return {"function": "replay", "events": events, "raw_commits": raw,
            "normalized": hashes, "anchors": gate["baselines"]["anchors"]}


def audit(corpus, run, gate, include_container=True, output=None, review_semantics=False):
    if isinstance(gate, Path):
        gate = read_json(gate)
    metadata = read_json(run / "run.json")
    index = load(corpus)
    packet = replay_packet(run, gate)
    packet["review_semantics"] = review_semantics
    replayed = compare_replay(index, packet)
    container = None
    if include_container:
        result = Offline().call("evaluator", ["/usr/local/bin/python3", "-m", "medtrace.gates", "packet"],
                                corpus=corpus, input_data=encode(packet))
        if result.returncode:
            raise RuntimeError("Evaluator could not replay the archived run")
        verified = json.loads(result.stdout)
        score_difference = None
        if verified["grading"] and replayed["grading"]:
            score_difference = round(replayed["grading"]["total"] - verified["grading"]["total"], 2)
        container = {"identical": verified == json.loads(encode(replayed)), "score_difference": score_difference,
                     "resources": result.resources}
    archive = {
        "metadata": metadata,
        "completed": read_json(run / "completed.json") if (run / "completed.json").exists() else None,
        "provider": audit_provider(metadata["family"], run, index), "tools": audit_tools(run),
        "native_rollout": audit_native_files(run), "replay": replayed, "isolated_replay": container,
    }
    write_atomic(output or run / "audit.json", encode(archive))
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("gate", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--review-semantics", action="store_true")
    args = parser.parse_args()
    output = audit(args.corpus, args.run, args.gate, output=args.output,
                   review_semantics=args.review_semantics)
    print(encode({
        "family": output["metadata"]["family"], "completed": bool(output["completed"]),
        "rounds": output["replay"]["rounds"], "usage": output["provider"]["totals"],
        "total": output["replay"]["grading"]["total"] if output["replay"]["grading"] else None,
        "provider_flags": len(output["provider"]["issues"]), "tool_flags": len(output["tools"]["issues"]),
    }).decode(), end="")


if __name__ == "__main__":
    main()
