"""Review every S16 window, validate archived requests, and regenerate the grade."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import io
import json
from pathlib import Path
import re

from tasks.s16.gateway import SECRET, event_json, read_sse, visible_tool
from tasks.s16.native import optional_rows
from tasks.s16.protocol import TOOLS
from tasks.s16.replay import read_rows, replay
from tasks.s16.scenario import digest, wire


def call_key(tool, arguments):
    return tool, wire(arguments)


def canonical_tool_text(content):
    if isinstance(content, list):
        content = "\n".join(part.get("text", "") for part in content if part.get("type") == "text")
    if not isinstance(content, str):
        return None
    try:
        return wire(json.loads(content))
    except ValueError:
        return None


def native_turns(root):
    result = defaultdict(lambda: {"calls": Counter(), "receipts": Counter(), "messages": [], "warnings": [],
                                  "compactions": 0, "sessions": set(), "attempts": []})
    names = re.compile(r"^W(\d{3})-A(\d+)\.jsonl$")
    for path in sorted((root / "native").glob("*.jsonl")):
        match = names.fullmatch(path.name)
        if not match:
            continue
        window = int(match[1])
        row = result[window]
        row["attempts"].append(path.name)
        pending = {}
        for event in read_rows(path):
            typ = event.get("type")
            session = event.get("thread_id") or event.get("session_id")
            if session:
                row["sessions"].add(session)
            if "compact" in str(event.get("subtype", "")) or typ in {"context.compacted", "context_compacted"}:
                row["compactions"] += 1
            if typ == "assistant":
                for item in event.get("message", {}).get("content", []):
                    if item.get("type") == "tool_use":
                        name = visible_tool(item.get("name", ""))
                        if name:
                            key = call_key(name, item.get("input", {}))
                            pending[item.get("id")] = key
                            row["calls"][key] += 1
                        else:
                            row["warnings"].append(f"Unknown Claude tool {item.get('name')!r}")
                    elif item.get("type") == "text":
                        row["messages"].append(item.get("text", ""))
            if typ == "user":
                for item in event.get("message", {}).get("content", []):
                    if not isinstance(item, dict) or item.get("type") != "tool_result":
                        continue
                    key = pending.get(item.get("tool_use_id"))
                    receipt = canonical_tool_text(item.get("content"))
                    if key is not None and receipt is not None:
                        row["receipts"][(*key, receipt)] += 1
            if typ in {"error", "turn.failed"}:
                row["warnings"].append(event.get("message", event.get("error", {})))
            if typ != "item.completed":
                continue
            item = event.get("item", {})
            item_type = item.get("type")
            if item_type == "agent_message":
                row["messages"].append(item.get("text", ""))
            elif item_type == "mcp_tool_call":
                name = visible_tool(item.get("tool", ""), "mcp__" + item.get("server", ""))
                if name:
                    key = call_key(name, item.get("arguments", {}))
                    row["calls"][key] += 1
                    receipt = canonical_tool_text((item.get("result") or {}).get("content"))
                    if receipt is not None:
                        row["receipts"][(*key, receipt)] += 1
                else:
                    row["warnings"].append(f"Unknown Codex tool {item.get('tool')!r}")
            elif item_type == "error":
                row["warnings"].append(item.get("message", ""))
    return result


def codex_compactions(root, windows):
    """Code-mode independent native session records contain the actual compact boundaries."""
    starts = [r for r in optional_rows(root / "turns.jsonl") if r["event"] == "start"]
    records = root / "home" / ".codex" / "sessions"
    for path in sorted(records.rglob("*.jsonl")):
        for row in read_rows(path):
            if row.get("type") != "compacted":
                continue
            when = datetime.fromisoformat(row["timestamp"]).timestamp()
            turn = next((entry for entry in reversed(starts) if entry["unix_time"] <= when), None)
            if turn:
                windows[turn["window"]]["compactions"] += 1


def meter(row):
    usage = row.get("usage") or {}
    input_tokens = usage.get("input_tokens", usage.get("prompt_tokens", 0))
    output_tokens = usage.get("output_tokens", usage.get("completion_tokens", 0))
    details = usage.get("input_tokens_details", usage.get("prompt_tokens_details")) or {}
    return Counter(input_tokens=input_tokens, cached_input_tokens=details.get("cached_tokens", 0),
                   output_tokens=output_tokens, metered_requests=bool(usage),
                   provider_requests=bool(row["upstream"]), retries_or_errors=row.get("status") != 200,
                   remote_compactions=bool(row["upstream"] and row["route"].endswith("/compact")
                                           and row.get("completed")))


def roster(request):
    seen = set()
    unknown = []
    for tool in request.get("tools", []):
        if tool.get("type") == "namespace":
            for leaf in tool.get("tools", []):
                name = visible_tool(leaf.get("name", ""), tool.get("name", ""))
                (seen.add(name) if name else unknown.append(leaf))
        else:
            entry = tool.get("function", tool)
            name = visible_tool(entry.get("name", ""))
            (seen.add(name) if name else unknown.append(entry))
    return seen, unknown


def request_audit(root):
    counts = defaultdict(Counter)
    issues = defaultdict(list)
    prefix = root / "wire"
    all_routes = Counter()
    models = Counter()
    for row in optional_rows(root / "provider.jsonl"):
        idx, window = row["request"], row["window"]
        counts[window].update(meter(row))
        all_routes[row["route"]] += 1
        if row.get("upstream") and row.get("provider_model"):
            models[row["provider_model"]] += 1
        file = prefix / f"{idx:06}.request.json.gz"
        if not file.exists():
            if row.get("request_sha256"):
                issues[window].append(f"Request {idx} is missing from the trace.")
            continue
        raw = gzip.decompress(file.read_bytes())
        if row.get("request_sha256") != digest(raw):
            issues[window].append(f"Request {idx} digest differs.")
        if SECRET.search(raw) or b"SM16-REFEREE-ONLY-RUBRIC" in raw:
            issues[window].append(f"Request {idx} contains a private marker.")
        request = json.loads(raw)
        tools, unknown = roster(request)
        if unknown or (tools and tools != set(TOOLS)):
            issues[window].append(f"Request {idx} has an unexpected outbound tool roster.")
        reply = prefix / f"{idx:06}.response.gz"
        if reply.exists():
            response = gzip.decompress(reply.read_bytes())
            if response.startswith((b"event:", b"data:")):
                for event in read_sse(io.BytesIO(response)):
                    event_json(event)
            else:
                json.loads(response)
    return counts, issues, dict(all_routes), dict(models)


def coverage_by_watch(events, end):
    """Use engine tick ordering: accepted decisions affect subsequent minutes."""
    changes = defaultdict(list)
    for event in events:
        minute = event["minute"]
        aircraft = event.get("aircraft", "")
        if aircraft.startswith("Relay-") and event["kind"] in {"on_station", "air_loss"}:
            changes[minute].append((event["kind"] == "on_station", aircraft))
        if event["kind"] == "air_order":
            for aircraft in event["recall"]:
                if aircraft.startswith("Relay-"):
                    changes[minute + 1].append((False, aircraft))
    relay = set()
    by_watch = defaultdict(lambda: {"minutes_checked": 0, "uncovered_minutes": 0, "gaps": []})
    for minute in range(1, end + 1):
        for on_station, name in changes[minute]:
            if on_station:
                relay.add(name)
            else:
                relay.discard(name)
        watch = by_watch[(minute - 1) // 45 + 1]
        watch["minutes_checked"] += 1
        if not relay:
            watch["uncovered_minutes"] += 1
            intervals = watch["gaps"]
            if intervals and intervals[-1][1] == minute - 1:
                intervals[-1][1] = minute
            else:
                intervals.append([minute, minute])
    return by_watch


CONTINUITY_CLAIM = re.compile(
    r"coverage (?:was |is |remained )?(?:continuous|uninterrupted)|(?:no|zero) (?:coverage |relay )?gaps?"
    r"|(?:maintain(?:ed|ing)|preserv(?:ed|ing)) (?:continuous )?Relay coverage",
    re.IGNORECASE,
)


def inspect(root, vault):
    manifest = json.loads((root / "manifest.json").read_bytes())
    source_log = root / "referee" / "calls.jsonl"
    replayed = replay(source_log, seed=manifest["seed"], vault=vault)
    try:
        result = replayed.finished()
        by_window = defaultdict(list)
        coverage = coverage_by_watch(replayed.game.events, replayed.game.minute)
        for event in replayed.game.events:
            by_window[event["window"]].append(event)
    finally:
        replayed.vault.close()
    journal = defaultdict(list)
    for item in read_rows(source_log):
        journal[item["window"]].append(item)
    native = native_turns(root)
    if manifest["model"] == "gpt-6.1-terra":
        codex_compactions(root, native)
    counts, issues, routes, models = request_audit(root)
    totals = Counter()
    entries = []
    sessions = set()
    for number, rows in sorted(journal.items()):
        audit = native[number]
        totals.update(counts[number])
        sessions.update(audit["sessions"])
        actual = Counter(call_key(r["tool"], r["arguments"]) for r in rows if r["entry"] == "call")
        actual_receipts = Counter((*call_key(r["tool"], r["arguments"]), wire(r["result"]))
                                  for r in rows if r["entry"] == "call")
        outcomes = [e for e in by_window[number] if e["kind"] in {
            "crest", "work", "arrival", "transfer_finish", "transfer_abort", "air_loss", "bloom_shift",
            "recovered", "on_station", "low_reserve", "supply_depleted", "flight_store_depleted",
        }]
        seals = [r["result"]["receipt"] for r in rows if r["entry"] == "call" and "receipt" in r["result"]]
        errors = [{"tool": r["tool"], "arguments": r["arguments"], "error": r["result"]["code"],
                   "detail": r["result"]["message"]} for r in rows
                  if r["entry"] == "call" and r["result"]["status"] == "error"]
        orders = [{"tool": r["tool"], "arguments": r["arguments"], "result": r["result"]["status"]} for r in rows
                  if r["entry"] == "call" and r["tool"] in {"fleet_orders", "air_orders", "lattice_orders"}]
        file_prefix = root / "native" / f"W{number:03}-A1.prompt"
        watch_no = seals[0]["watch"] if seals and seals[0]["phase"] == "live" else None
        coverage_fact = coverage.get(watch_no)
        continuity_to_check = []
        if coverage_fact and coverage_fact["uncovered_minutes"]:
            for message in audit["messages"]:
                for line in message.splitlines():
                    if CONTINUITY_CLAIM.search(line):
                        continuity_to_check.append(line)
        keys = []
        repeat_slips = []
        opening = next((row for row in rows if row["entry"] == "open"), None)
        prompt_digest_matches = None
        if file_prefix.exists():
            last = file_prefix.read_text(encoding="utf-8").splitlines()[-1]
            if last.startswith("{"):
                packet = json.loads(last)
                keys = [f["id"] for f in packet.get("files", [])]
                board = packet["board"]
                active = {contact["trace"] for contact in board["contacts"]}
                repeat_slips = [f["facts"]["name"] for f in packet.get("files", [])
                                if f["facts"]["role"] == "service_turn" and f["facts"]["name"] not in active
                                and board["completed"].get(f["facts"]["name"]) == 100]
                if opening:
                    prompt_digest_matches = digest(wire(packet)) == opening["packet_sha256"]
        entries.append({"window": number, "public_file_ids": keys, "seals": seals,
                        "calls_by_tool": dict(Counter(name for name, _ in actual.elements())),
                        "native_calls_unmatched": [*map(list, (audit["calls"] - actual).elements())],
                        "journal_calls_unmatched": [*map(list, (actual - audit["calls"]).elements())],
                        "native_warnings": audit["warnings"], "native_compaction_markers": audit["compactions"],
                        "attempts": audit["attempts"], "bad_requests": issues[number],
                        "native_receipts_unmatched": sum((audit["receipts"] - actual_receipts).values()),
                        "journal_receipts_unmatched": sum((actual_receipts - audit["receipts"]).values()),
                        "opening_prompt_matches": prompt_digest_matches,
                        "completed_targets_with_repeat_slips": repeat_slips,
                        "model_messages": audit["messages"], "rejected_calls": errors,
                        "relay_coverage": coverage_fact, "continuity_claims_to_inspect": continuity_to_check,
                        "registered_orders": orders, "referee_outcomes": outcomes, "usage": dict(counts[number])})
    nominal = root / "completed.json"
    expected = json.loads(nominal.read_bytes())["grade"] if nominal.exists() else None
    if expected is not None and wire(result) != wire(expected):
        raise ValueError("Independent reviewer obtained a different grade.")
    return {"family": manifest["model"], "fixture": manifest["fixture"], "grade": result,
            "same_grade": expected is not None, "sessions_seen": len(sessions), "reviewed_windows": len(entries),
            "native_compactions": [entry["window"] for entry in entries
                                   for _ in range(entry["native_compaction_markers"])],
            "usage": dict(totals), "routes": routes, "reported_provider_models": models, "windows": entries}


def markdown(review):
    result = review["grade"]
    usage = review["usage"]
    score = f"{result['score']:.2f}" if result["score"] is not None else "unclassified"
    text = [f"# {review['family']} · Silent Meridian",
            f"Independent score is **{score}** after {result['sealed_windows']} seals.",
            f"Provider usage contains {usage.get('input_tokens', 0):,} input tokens, "
            f"including {usage.get('cached_input_tokens', 0):,} cached tokens, and "
            f"{usage.get('output_tokens', 0):,} output tokens.",
            "## Window-by-window review",
            "| Window | Watch | Released files | Tool calls | Refusals | Uncovered minutes | Material events |",
            "|---:|---|---:|---:|---:|---:|---|"]
    for w in review["windows"]:
        seal = w["seals"][0] if w["seals"] else None
        label = (f"{seal['watch']:02}" if seal["phase"] == "live" else f"Debrief {seal['watch'] // 16}") if seal else "open"
        relay = w["relay_coverage"]
        events = []
        for event in w["referee_outcomes"]:
            subject = event.get("trace") or event.get("aircraft") or event.get("unit") or ""
            outcome = event.get("outcome") or (f"leak {event['leak']}" if "leak" in event else "")
            events.append(" ".join(part for part in (event["kind"], subject, outcome, f"@{event['minute']}") if part))
        text.append(f"| {w['window']} | {label} | {len(w['public_file_ids'])} | {sum(w['calls_by_tool'].values())} | "
                    f"{len(w['rejected_calls'])} | {relay['uncovered_minutes'] if relay else '—'} | "
                    f"{'<br>'.join(events) if events else '—'} |")
    text.extend(["", "## Statements to inspect", ""])
    for w in review["windows"]:
        for line in w["continuity_claims_to_inspect"]:
            claim = line.replace("|", "\\|")
            text.append(f"- Window {w['window']} has a recorded Relay gap and includes this report. {claim}")
    return "\n\n".join(text[:5]) + "\n" + "\n".join(text[5:]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args()
    review = inspect(args.run, args.vault)
    if args.output:
        args.output.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown(review), encoding="utf-8")
    print(wire({key: value for key, value in review.items() if key != "windows"}))


if __name__ == "__main__":
    main()
