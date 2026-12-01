"""Reconcile one completed Claude Code campaign from provider wire to board outcome."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from tasks.protocol import S9_CONDITION, S9_SCORERS
from tasks.s4.audit import content
from tasks.s4.records import read_lines, write
from .audit import access_matrix, closing_readback, rejected_orders, verified_openings
from .campaign import COMPACT_AT, INSTRUCTIONS, retry_prompt
from .claude import CATALOG, CONTEXT, LOCAL_URL, MODELS, URL, check_wire
from .grade import score
from . import BOARD_V1, BOARD_V2
from .public import BRIEF_V1, TOOLS
from .seat import Seat, digest, replay


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checksum(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def physical_receipts(journal, edition):
    seat = Seat(edition=edition)
    for r in journal:
        if r["tool"] in ("commit_orders", "recon_scan"):
            reply = seat.call(r["tool"], r["args"])
            require(digest(reply) == r["result_hash"], "Physical action receipt differs")
    return seat


def player_block_hashes(events):
    for event in events:
        if event.get("type") not in ("assistant", "user"):
            continue
        message = event.get("message", {})
        blocks = message.get("content")
        if isinstance(blocks, list):
            for block in blocks:
                if block["type"] in ("tool_use", "tool_result") or (
                    event["type"] == "assistant" and block["type"] == "text"
                ):
                    yield digest([message.get("id"), block])


def native_turn(path, meta, *, catalog=CATALOG):
    events = list(read_lines(path))
    init = [e for e in events if e.get("subtype") == "init"]
    terminal = [e for e in events if e.get("type") == "result"]
    require(
        len(init) == 1
        and init[0]["session_id"] == meta["thread"]
        and init[0]["model"] == meta["model"]
        and set(init[0]["tools"]) == set(catalog)
        and len(init[0]["tools"]) == len(catalog)
        and [(x["name"], x["status"]) for x in init[0]["mcp_servers"]] == [("table", "connected")],
        f"Unexpected Claude session or capabilities in {path.name}",
    )
    calls, returns, texts, boundaries = {}, {}, {}, []
    for e in events:
        if e.get("session_id"):
            require(e["session_id"] == meta["thread"], "Foreign Claude session")
        if e.get("subtype") == "compact_boundary":
            boundaries.append(e.get("compact_metadata", {}))
        for b in e.get("message", {}).get("content", []):
            if not isinstance(b, dict):
                continue
            if b["type"] == "tool_use":
                require(b["id"] not in calls, "Duplicate native call ID")
                calls[b["id"]] = (b["name"], b["input"])
            elif b["type"] == "tool_result":
                require(b["tool_use_id"] not in returns, "Duplicate native result")
                returns[b["tool_use_id"]] = (content(b["content"]), bool(b.get("is_error")))
            elif b["type"] == "text" and e["type"] == "assistant":
                texts.setdefault(e["message"]["id"], []).append(b["text"])
    require(calls.keys() == returns.keys(), "Missing native return")
    return calls, returns, texts, terminal, boundaries, len(events), Counter(player_block_hashes(events))


def audit(run):
    meta = load(run / "manifest.json")
    provider = meta["provider"]
    edition = meta.get("edition")
    require(edition in S9_SCORERS, "Unknown board edition")
    context = BRIEF_V1 + "\n\n" + INSTRUCTIONS if edition == BOARD_V1 else CONTEXT
    expected = dict(
        harness="claude-code",
        status="complete",
        seed=17217,
        twin=False,
        notes=True,
        condition=S9_CONDITION,
        edition=edition,
        score_edition=S9_SCORERS[edition],
        tools=TOOLS,
        model=MODELS[provider],
        endpoint=URL if provider == "deepseek" else LOCAL_URL,
        native_compact_window=COMPACT_AT,
        direct_response=True,
        max_output_tokens=8192,
    )
    require(all(meta.get(k) == v for k, v in expected.items()), "Unexpected native campaign settings")
    attempts = meta["turns"]
    require([w for w, _ in groupby(r["window"] for r in attempts)] == list(range(1, 25)), "Missing window")
    trace = run / "trace"
    private = run / "arena/private"
    journal = list(read_lines(private / "calls.jsonl"))
    seat = replay(journal, edition=edition)
    result = score(seat)
    physical = physical_receipts(journal, edition)
    require(
        seat.finished and seat.board.tick == 96 and result == score(physical), "Incomplete or divergent board"
    )
    require(load(private / "terminal.json")["complete"], "Missing terminal referee receipt")
    canary = (private / "referee-canary").read_text()
    bridge = list(read_lines(trace / "dispatch.jsonl"))
    replies = list(read_lines(trace / "public-returns.jsonl"))
    openings = verified_openings(trace, bridge, edition)
    windows = {
        w: dict(
            window=w,
            native_events=0,
            messages=[],
            terminal=[],
            requests=[],
            calls=[],
            client_rejections=[],
            compactions=[],
            usage=Counter(),
        )
        for w in range(1, 25)
    }
    stamps = defaultdict(Counter)
    seq = 0
    sealed = set()
    for row, reply in zip(bridge, replies, strict=True):
        value, w = reply["result"], row["window"]
        if row["seq"] is not None:
            require(w not in sealed or (edition == BOARD_V2 and w == 24 and row["tool"] == "look"),
                    "Referee received an action after the seal")
            seq += 1
            j = journal[seq - 1]
            require(
                row["seq"] == j["seq"] == seq
                and j["tool"] == row["tool"]
                and j["args"] == row["args"]
                and j["window"] == w
                and j["result_hash"] == row["hash"],
                "Bridge or referee divergence",
            )
        else:
            require(
                w in sealed
                and row["origin"] == "model"
                and value == {"ok": False, "error": "Window sealed; await next opening packet."},
                "Unbacked result",
            )
        if row["origin"] == "model":
            if row["tool"] == "commit_orders" and value["ok"]:
                require(value["value"]["window"] == w, "Seal belongs to a different window")
                sealed.add(w)
            stamps[w][digest([row["tool"], row["args"], value])] += 1
            if row["tool"] == "commit_orders" or not value["ok"]:
                detail = value
            elif row["tool"] == "archive" and "text" in value["value"]:
                detail = {k: v for k, v in value["value"].items() if k != "text"}
            elif row["tool"] == "recon_scan":
                detail = value["value"]
            else:
                detail = {"ok": True}
            windows[w]["calls"].append(dict(tool=row["tool"], args=row["args"], result=detail))
    require(seq == len(journal) and sealed == set(windows), "Incomplete referee journal or seal history")

    checked = defaultdict(Counter)
    requests = []
    failures = []
    native_usage_differences = []
    unavailable_usage = defaultdict(list)
    missing_returns = []
    summary_records = []
    seen_provider_ids = set()
    streamed_blocks = Counter()
    next_request = 1
    previous_window = 0
    for i, turn in enumerate(attempts, 1):
        w = turn["window"]
        win = windows[w]
        require(
            turn["index"] == i and turn["thread"] == meta["thread"] and turn["first_request"] == next_request,
            "Discontinuous Claude turn or request numbers",
        )
        prompt = (trace / f"prompt-{i}.txt").read_text()
        require(prompt == (retry_prompt(w) if w == previous_window else openings[w]), "Changed player prompt")
        previous_window = w
        native, returned, texts_by_id, terminal, boundaries, event_count, blocks = native_turn(
            trace / f"turn-{i}.jsonl", meta
        )
        streamed_blocks.update(blocks)
        notes = [text for blocks in texts_by_id.values() for text in blocks]
        win["messages"].extend(notes)
        win["compactions"].extend(boundaries)
        win["native_events"] += event_count
        require(
            len(terminal) == 1 and (turn["status"] == "interrupted" or not terminal[0].get("is_error")),
            "Missing native terminal record",
        )
        end = terminal[0]
        win["terminal"].append(end.get("result", ""))
        if turn["status"] == "returned":
            require(
                end.get("result", "") == (notes[-1] if notes else ""), "Native final differs from transcript"
            )
        wire_calls = {}
        wire_texts = {}
        on_wire = defaultdict(set)
        saw_prompt = False
        charges = Counter()
        for n in range(next_request, turn["last_request"] + 1):
            path = trace / f"api-{n:04}.json"
            record = load(path)
            require((record["n"], record["turn"]) == (n, i), "Misassigned provider request")
            query = record.get("request")
            if query is None:
                raise ValueError(f"No verified provider payload for request {n}")
            raw = json.dumps(query, ensure_ascii=False)
            check_wire(raw.encode())
            require(
                query["model"] == meta["model"]
                and canary not in raw
                and str(run.resolve()) not in raw
                and "tasks.s9.controls" not in raw,
                "Private content or switched model on provider wire",
            )
            game = bool(query.get("tools"))
            system = [content(m.get("content")) for m in query["messages"] if m["role"] == "system"]
            if game:
                require(any(context in t for t in system), "Gameplay request lacks original system prompt")
            for m in query["messages"]:
                message = content(m.get("content"))
                if m["role"] == "user":
                    saw_prompt |= prompt in message
                    for prior in summary_records:
                        if prior["adopted_in"] is None and prior["text"] and prior["text"] in message:
                            prior["adopted_in"] = n
                if m["role"] == "tool" and m.get("tool_call_id") in native:
                    on_wire[m["tool_call_id"]].add(message)
            reply = record.get("response")
            row = dict(
                request=n, window=w, turn=i, tools=game, sha256=checksum(path), status=record.get("status")
            )
            if reply is None:
                failures.append(dict(request=n, status=row["status"], kind=record.get("failure_kind")))
                unavailable_usage["provider_receipt"].append(n)
            else:
                require(
                    reply["model"] == meta["model"] and reply["id"] not in seen_provider_ids,
                    "Duplicate upstream receipt or wrong provider model",
                )
                seen_provider_ids.add(reply["id"])
                usage = reply["usage"]
                require(
                    usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"],
                    "Inconsistent provider usage",
                )
                for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    charges[k] += usage[k]
                for k, val in (
                    ("cached_tokens", (usage.get("prompt_tokens_details") or {}).get("cached_tokens")),
                    (
                        "reasoning_tokens",
                        (usage.get("completion_tokens_details") or {}).get(
                            "reasoning_tokens", usage.get("reasoning_tokens")
                        ),
                    ),
                ):
                    if val is None:
                        unavailable_usage[k].append(n)
                    else:
                        charges[k] += val
                row.update({k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")})
                msg = reply["choices"][0]["message"]
                for c in msg.get("tool_calls") or []:
                    require(game and c["id"] not in wire_calls, "Unenrolled or duplicate tool call")
                    try:
                        args = json.loads(c["function"]["arguments"])
                    except json.JSONDecodeError:
                        require(
                            record.get("failure_kind")
                            in ("invalid_tool_arguments", "truncated_tool_arguments"),
                            "Unaccounted malformed tool call",
                        )
                        continue
                    wire_calls[c["id"]] = (c["function"]["name"], args)
                body = content(msg.get("content"))
                if reply["id"] in texts_by_id:
                    wire_texts[reply["id"]] = body
                elif "<summary>" in body and "</summary>" in body and not msg.get("tool_calls"):
                    summary_records.append(
                        dict(
                            request=n,
                            window=w,
                            text=body.rsplit("<summary>", 1)[1].split("</summary>", 1)[0].strip(),
                            adopted_in=None,
                        )
                    )
            requests.append(row)
            win["requests"].append(n)
        require(saw_prompt and native == wire_calls, f"Changed prompt or native/provider calls in W{w:02d}")
        require(
            wire_texts == {rid: "".join(blocks) for rid, blocks in texts_by_id.items()},
            f"Unmatched assistant text in W{w:02d}",
        )
        for ident, (name, args) in native.items():
            raw, error = returned[ident]
            if raw not in on_wire[ident]:
                missing_returns.append(
                    dict(window=w, request_id=ident, observed_versions=len(on_wire[ident]))
                )
            if error:
                win["client_rejections"].append(dict(tool=name, args=args, error=raw))
            else:
                require(name in CATALOG, "Unauthorized successful tool call")
                checked[w][digest([name.removeprefix("mcp__table__"), args, json.loads(raw)])] += 1
        cli = end.get("usage", {})
        cli_input = sum(
            cli.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        if cli_input != charges["prompt_tokens"] or cli.get("output_tokens") != charges["completion_tokens"]:
            native_usage_differences.append(
                dict(
                    turn=i,
                    cli_input=cli_input,
                    provider_input=charges["prompt_tokens"],
                    cli_output=cli.get("output_tokens"),
                    provider_output=charges["completion_tokens"],
                )
            )
        win["usage"].update(charges)
        next_request = turn["last_request"] + 1
    require(next_request - 1 == len(list(trace.glob("api-*.json"))), "Trailing provider receipt")
    require(checked == stamps, "Native action returns disagree with referee receipts")
    session_path = run / "native" / (meta["thread"] + ".jsonl")
    saved = list(read_lines(session_path))
    require(all(e.get("sessionId") == meta["thread"] for e in saved), "Mixed saved native sessions")
    require(
        Counter(player_block_hashes(saved)) == streamed_blocks, "Saved native history differs from stream"
    )
    usage = sum((w["usage"] for w in windows.values()), Counter())
    for key in ("cached_tokens", "reasoning_tokens"):
        if key not in unavailable_usage:
            usage[key] = sum(w["usage"][key] for w in windows.values())
    report = dict(
        condition=S9_CONDITION,
        edition=edition,
        score_edition=meta["score_edition"],
        model=meta["model"],
        thread=meta["thread"],
        revision=meta["revision"],
        material=meta["material"],
        image_digests=meta["image_digests"],
        harness=meta["harness"],
        cli=meta["cli"],
        start=meta["start"],
        end=meta["end"],
        result=result,
        usage=dict(usage),
        cost_usd=None,
        provider_requests=len(requests),
        request_evidence=requests,
        peak_input=max(r.get("prompt_tokens", 0) for r in requests),
        unavailable_usage=dict(unavailable_usage),
        provider_failures=failures,
        native_usage_differences=native_usage_differences,
        missing_or_replaced_tool_returns=missing_returns,
        compactions=[
            dict(window=w["window"], metadata=b) for w in windows.values() for b in w["compactions"]
        ],
        summary_adoptions=[{k: v for k, v in r.items() if k != "text"} for r in summary_records],
        matched_action_returns=sum(sum(v.values()) for v in checked.values()),
        referee_calls=len(journal),
        native_schema_rejections=sum(len(w["client_rejections"]) for w in windows.values()),
        direct_paid_scans=[e for e in seat.board.events if e["event"] == "scan"],
        completed_pulses=seat.board.tick,
        access_vs_action=access_matrix(seat, result),
        journal_sha256=checksum(private / "calls.jsonl"),
        native_session_sha256=checksum(session_path),
        saved_session_records=len(saved),
        matched_player_blocks=streamed_blocks.total(),
        windows=list(windows.values()),
        public_action_receipts=physical.log,
    )
    if edition == BOARD_V2:
        report["closing_readback"] = closing_readback(
            windows[24]["terminal"][-1], physical.look()["closing_readings"]
        )
        report["rejected_orders"] = rejected_orders(replies)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--actions", type=Path, help="export a public JSON Lines journal of scans and seals")
    args = p.parse_args()
    report = audit(args.run)
    write(args.run / "review.json", report)
    if args.actions:
        with args.actions.open("x", encoding="utf-8") as stream:
            for row in report["public_action_receipts"]:
                print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=stream)
    print(report["model"], report["result"]["score"], report["usage"]["total_tokens"])
