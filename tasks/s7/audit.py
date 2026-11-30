"""Read every private provider and Claude Code event, then verify the host replay."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .briefs import public_brief
from .engine import Casebook, Session, corpus, digest, initial
from .review import reviewed_flags


def audit(run, assets, timeline=None):
    meta = json.loads((run / "manifest.json").read_text())
    trace = run / "trace"
    usage = Counter()
    statuses = Counter()
    tools = set()
    models = set()
    wire_calls = {}
    request_numbers = {}
    outcomes = {}
    wire_results = {}
    leaks = set()
    hashes = hashlib.sha256()
    native = Counter()
    calls = {}
    results = {}
    native_payloads = Counter()
    compactions = 0
    errors = Counter()
    for path in sorted(trace.glob("api-*.json")):
        raw = path.read_bytes()
        hashes.update(hashlib.sha256(raw).digest())
        row = json.loads(raw)
        statuses[str(row.get("status", "interrupted"))] += 1
        req = row.get("request", {})
        public_input = json.dumps(req, ensure_ascii=False).replace('\\"', '"')
        if re.search(r"\bark-[a-f0-9-]{24,}", public_input, re.IGNORECASE):
            leaks.add("provider credential pattern")
        for marker in (
            '"score":',
            "tasks.s7.questions",
            "unique_primary_dialogue_words_by_chapter",
            "ARK_API_KEY",
        ):
            if marker in public_input:
                leaks.add(marker)
        tools.update(t["function"]["name"] for t in req.get("tools", []))
        for m in req.get("messages", []):
            if m["role"] == "tool":
                wire_results[m["tool_call_id"]] = m["content"]
        reply = row.get("response", {})
        if not reply:
            continue
        models.add(reply["model"])
        u = reply["usage"]
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage[k] += u[k]
        usage["cached_prompt_tokens"] += u.get("prompt_tokens_details", {}).get(
            "cached_tokens", 0
        )
        msg = reply["choices"][0]["message"]
        for c in msg.get("tool_calls") or []:
            request_numbers[c["id"]] = row["n"]
            wire_calls[c["id"]] = json.loads(c["function"]["arguments"])
    images = 0
    for path in sorted(trace.glob("turn-*.jsonl")):
        for line in path.read_bytes().splitlines():
            hashes.update(hashlib.sha256(line).digest())
            e = json.loads(line)
            native[e["type"]] += 1
            compactions += int(e.get("subtype") == "compact_boundary")
            for b in e.get("message", {}).get("content", ()):
                if not isinstance(b, dict):
                    continue
                if b["type"] == "tool_use":
                    calls[b["id"]] = b["input"]
                if b["type"] == "tool_result":
                    k = b["tool_use_id"]
                    content = b["content"]
                    if b.get("is_error"):
                        message = (
                            content if isinstance(content, str) else content[0]["text"]
                        )
                        errors[message] += 1
                        outcomes[k] = message
                        results[k] = False
                    else:
                        results[k] = True
                        outcomes[k] = "accepted"
                        actual = e["tool_use_result"][0]
                        if actual["type"] == "image":
                            src = actual["source"]
                            value = {
                                "type": "image",
                                "data": src["data"],
                                "mimeType": src["media_type"],
                            }
                        else:
                            value = json.loads(actual["text"])
                        native_payloads[(digest(calls[k]), digest(value))] += 1
                        if isinstance(content, list) and content[0]["type"] == "image":
                            images += 1
    if timeline is not None:
        with timeline.open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(
                ("provider_request", "action", "submitted_version", "outcome")
            )
            for key, args in calls.items():
                writer.writerow(
                    (
                        request_numbers.get(key),
                        args.get("action", "look"),
                        args.get("version", ""),
                        outcomes.get(key, "missing"),
                    )
                )
    session = Session(corpus(assets / "game.db"), run / "receipts.sqlite", assets)
    replay = session.replay()
    world = Casebook(session.source, initial(), assets)
    replayed_payloads = Counter()
    accepted_by_chapter = Counter()
    for (raw_request,) in session.log.execute(
        "SELECT request FROM events ORDER BY seq"
    ):
        args = json.loads(raw_request)
        accepted_by_chapter[world.s["chapter"]] += 1
        value = world.act(args)
        value.pop("score", None)
        if meta.get("player_instructions") == "casebook-1-ark-text-3":
            public_brief(value)
        replayed_payloads[(digest(args), digest(value))] += 1

    def canonical(args):
        return json.dumps(args, sort_keys=True)

    logged = Counter(
        canonical(json.loads(row[0]))
        for row in session.log.execute("SELECT request FROM events")
    )
    accepted = Counter(canonical(calls[k]) for k, ok in results.items() if ok)
    answers = [
        json.loads(r[0])["answer"]
        for r in session.log.execute(
            "SELECT request FROM events WHERE json_extract(request,'$.action')='file' ORDER BY seq"
        )
    ]
    state = json.loads(
        session.log.execute("SELECT state FROM run WHERE id=1").fetchone()[0]
    )
    filings = list(zip(answers, state["filings"], strict=True))
    reviewed = reviewed_flags(filings)
    return {
        "replay": replay,
        "filings": filings,
        "reviewed_flags": reviewed,
        "reviewed_score": round(100 * sum(reviewed) / 12, 2)
        if replay["complete"]
        else None,
        "usage": dict(usage),
        "http_status": dict(statuses),
        "models": sorted(models),
        "tools": sorted(tools),
        "leak_markers": sorted(leaks),
        "native": dict(native),
        "compactions": compactions,
        "accepted_by_chapter": dict(accepted_by_chapter),
        "all_native_payloads_match_blind_replay": native_payloads == replayed_payloads,
        "calls": len(calls),
        "results": len(results),
        "errors": dict(errors),
        "native_images": images,
        "upstream_image_placeholders": sum(
            "[Image: source:" in str(s) for s in wire_results.values()
        ),
        "all_results_matched": calls.keys() == results.keys(),
        "api_calls_match_native": wire_calls == calls,
        "accepted_match_ledger": accepted == logged,
        "trace_digest": hashes.hexdigest(),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--assets", required=True, type=Path)
    p.add_argument("--timeline", type=Path)
    args = p.parse_args()
    print(json.dumps(audit(args.run, args.assets, args.timeline), indent=2))
