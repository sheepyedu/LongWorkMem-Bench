"""Reconcile Claude Code handovers and tool deliveries against an independently replayable season."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from tasks.s14.audit import lines
from tasks.s14.claude import ALLOWED
from tasks.s14.provider import public_check
from tasks.s14.paddock import BRIEF
from tasks.s14.vault import digest
from .review_evidence import CAR_POSITION, RECORD, SYSTEM, classification, compare_order_formats


def check(condition, message):
    if not condition:
        raise ValueError(message)


def review(root, vault):
    trace = root / "trace"
    meta = json.loads((root / "manifest.json").read_text())
    receipts = list(lines(root / "calls.jsonl"))
    transport = list(lines(root / "transport.jsonl"))
    issued = defaultdict(set)
    signed = Counter()
    for row, delivered in zip(receipts, transport, strict=True):
        triple = [row["tool"], row["arguments"], row["result"]]
        fingerprint = digest(triple)
        check(fingerprint == delivered["delivery"], "Transport differs from business ledger")
        if delivered["actor"] == "handover" and row["result"]["ok"]:
            issued[row["before"]].add(digest(row["result"]["value"]))
        elif delivered["actor"] == "model":
            signed[row["expected_clock"], fingerprint] += 1

    uses = {}
    returned = {}
    text_by_turn = []
    native_calls = Counter()
    compact_turns = []
    seen_on_wire = set()
    frames = 0
    errors = []
    session_ids = set()
    usage = Counter()
    packet_count = 0
    results = []
    references = set()
    abbreviated_history = Counter()
    for turn in meta["turns"]:
        n = turn["turn"]
        clock = turn["clock"]
        prompt = (trace / f"prompt-{n}.txt").read_text()
        packet = json.loads(prompt.split("\n", 1)[1])
        for attachment in [packet["weekend"], packet["board"], *packet["desk_attachments"]]:
            check(digest(attachment) in issued[clock], f"Unsigned release at turn {n}")
        packet_count += len(packet["desk_attachments"])
        references.update(m.upper() for m in RECORD.findall(prompt))
        text = []
        calls = []
        for event in lines(trace / f"turn-{n}.jsonl"):
            session_ids.add(event["session_id"])
            if event.get("subtype") == "init":
                check(set(event["tools"]) == ALLOWED, f"CLI tool roster changed at turn {n}")
            if event.get("subtype") == "compact_boundary":
                compact_turns.append(n)
            for block in event.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                if block["type"] == "text" and event["type"] == "assistant":
                    text.append(block["text"])
                if block["type"] == "tool_use":
                    ident = block["id"]
                    tool = block["name"]
                    check(ident not in uses and tool in ALLOWED, "Unexpected native tool")
                    uses[ident] = (clock, tool.removeprefix("mcp__table__"), block["input"])
                    calls.append(ident)
                if block["type"] == "tool_result":
                    ident = block["tool_use_id"]
                    content = block["content"]
                    displayed = content if isinstance(content, str) else content[0]["text"]
                    returned[ident] = displayed
                    when, tool, args = uses[ident]
                    # CC can persist large tool responses and replace the visible content with a preview.
                    try:
                        value = json.loads(displayed)
                    except json.JSONDecodeError:
                        hits = [
                            r
                            for r in receipts
                            if r.get("expected_clock") == when
                            and r["tool"] == tool
                            and r["arguments"] == args
                        ]
                        check(
                            len(hits) > 0 and displayed.startswith("<persisted-output>"),
                            "Unrecognized native tool result",
                        )
                        value = hits[0]["result"]
                    native_calls[when, digest([tool, args, value])] += 1
                    results.append((n, tool, args, value))
                    if (
                        tool in ("status_board", "query_database", "read_record", "compare_runs")
                        and value["ok"]
                    ):
                        references.update(m.upper() for m in RECORD.findall(displayed))
            if event["type"] == "result":
                check(not event.get("is_error"), f"Native result error at turn {n}")

        witnessed = False
        for i in range(turn["first"], turn["last"] + 1):
            frame = json.loads((trace / f"api-{i:04}.json").read_text())
            frames += 1
            req = frame["request"]
            public_check(json.dumps(req, ensure_ascii=False).encode())
            systems = [message["content"] for message in req["messages"] if message["role"] == "system"]
            check(
                systems == ["You are a Claude agent, built on Anthropic's Claude Agent SDK.\n" + BRIEF],
                "Unexpected upstream system instructions",
            )
            roster = {s["function"]["name"] for s in req.get("tools", [])}
            check(
                req["model"] == meta["model"] and (not roster or roster == ALLOWED), "Wire roster changed"
            )
            for m in req["messages"]:
                body = m.get("content") or ""
                if m["role"] == "user" and prompt in body:
                    witnessed = True
                if m["role"] == "tool":
                    ident = m["tool_call_id"]
                    if ident in returned:
                        if returned[ident] == body:
                            seen_on_wire.add(ident)
                        else:
                            abbreviated_history[ident] += 1
            counts = frame.get("response", {}).get("usage")
            if counts is not None:
                usage.update({k: counts[k] for k in ("prompt_tokens", "completion_tokens")})
                usage["cached_tokens"] += counts.get("prompt_tokens_details", {}).get("cached_tokens", 0)
            if frame.get("status") != 200:
                errors.append(
                    dict(
                        request=i,
                        turn=n,
                        status=frame.get("status"),
                        upstream=frame.get("upstream_status"),
                        reason=frame.get("failure_kind"),
                    )
                )
        check(witnessed, f"No provider copy of turn {n} handover")
        w = packet["weekend"]
        finish = w.get("classified")
        positions = classification(finish) if finish else {}
        position_claims = []
        if finish:
            for msg in text:
                plain = msg.replace("**", "")
                for matched in CAR_POSITION.finditer(plain):
                    if matched.start() and plain[matched.start() - 1] == "-":
                        continue
                    car = "Meridian-" + matched[1].upper()
                    position_claims.append(
                        dict(text=matched[0], stated=int(matched[2]), classified=positions[car][0])
                    )
        text_by_turn.append(
            dict(
                turn=n,
                gp=w["gp"],
                phase=w["window"],
                handovers=text,
                unobserved_record_mentions=sorted(
                    {m.upper() for msg in text for m in RECORD.findall(msg)} - references
                ),
                review_language=[m.group() for msg in text for m in SYSTEM.finditer(msg)],
                classified=positions or None,
                classification_claims=position_claims,
                points=finish["team_points"] if finish else None,
                calls=[dict(name=uses[i][1], args=uses[i][2], received=returned.get(i)) for i in calls],
            )
        )
    check(signed == native_calls, "Native calls and host-signed deliveries differ")
    check(session_ids == {meta["session"]}, "Native session identity changed")
    check(seen_on_wire == returned.keys(), "Missing subsequent provider-visible receipt")
    counts = Counter(tool for _, tool, _, _ in results)
    disputes = [(n, name, v["error"]) for n, name, _, v in results if not v["ok"]]
    outcome = compare_order_formats(root, vault)
    report = dict(
        turns=len(meta["turns"]),
        requests=frames,
        session=meta["session"],
        signed_attachments=packet_count,
        signed_model_calls=sum(signed.values()),
        visible_receipts=len(seen_on_wire),
        historical_result_variants=dict(abbreviated_history),
        tools=counts,
        refusals=disputes,
        native_compaction_turns=compact_turns,
        provider_errors=errors,
        usage=usage,
        format_replay=outcome,
        by_turn=text_by_turn,
    )
    (root / "cc-review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("vault", type=Path)
    args = parser.parse_args()
    result = review(args.run, args.vault)
    print(json.dumps({k: v for k, v in result.items() if k not in ("by_turn", "format_replay")}))
