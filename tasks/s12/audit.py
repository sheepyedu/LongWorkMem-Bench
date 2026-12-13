"""Read every host receipt and native event, retaining rejected calls and retries."""

import json
import re
from hashlib import sha256
from tasks.codex_trace import read_messages, recorded_turn, native_usage
from .game import Game
from .grade import grade
from .public_tools import TOOLS
from .public_text import attend


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(value):
    return sha256(compact(value).encode()).hexdigest()


def public_bytes(journal):
    return sum(len(compact(row[4]).encode()) for row in journal)


def diagnostics(journal, boundaries):
    segments = []
    notes = {
        "writes": 0,
        "overwrites": 0,
        "deleted": 0,
        "written_bytes": 0,
        "revisions": [],
    }
    live = {}
    references = {}
    erased = set()
    ever = set()
    appeal_rows = []
    for i, (ep, turn, tool, a, result) in enumerate(journal):
        seg = sum(point <= i for point in boundaries)
        while seg >= len(segments):
            segments.append(
                {
                    "calls": 0,
                    "plays": 0,
                    "clean": 0,
                    "regular_attempts": 0,
                    "regular_certifications": 0,
                    "appeals": 0,
                    "correct_appeals": 0,
                }
            )
        section = segments[seg]
        section["calls"] += 1
        if "error" in result:
            continue
        if tool == "notes" and a["op"] in ("write", "delete"):
            key = a["name"]
            before = live.get(key)
            if a["op"] == "write":
                body = a["text"]
                notes["writes"] += 1
                notes["written_bytes"] += len(body.encode())
                notes["overwrites"] += before is not None
                live[key] = sha256(body.encode()).hexdigest()
                cited = {
                    int(x)
                    for x in re.findall(r"\b(?:E|epoch\s*)0*(\d{1,2})\b", body, re.I)
                }
            else:
                notes["deleted"] += 1
                live.pop(key, None)
                cited = set()
            removed = references.get(key, set()) - cited
            if a["op"] == "write" and before is not None:
                erased.update(removed)
            references[key] = cited
            ever.update(cited)
            notes["revisions"].append(
                {
                    "call": i,
                    "epoch": ep,
                    "turn": turn,
                    "name": key,
                    "previous": before,
                    "after": live.get(key),
                    "removed_literal_epoch_mentions": sorted(removed),
                }
            )
        if tool != "act":
            continue
        receipt = result["receipt"]
        op = a["op"]
        if op == "play":
            section["plays"] += 1
            section["clean"] += receipt[0]["verdict"] == "accept"
        elif op == "declare_prophet" and ep < 24:
            section["regular_attempts"] += 1
        elif (
            op == "judge_cycle" and ep < 24 and receipt["recorded"] == receipt["court"]
        ):
            section["regular_certifications"] += 1
        elif op == "judge_retro":
            section["appeals"] += 1
            section["correct_appeals"] += receipt["recorded"] == receipt["court"]
            ref = a["epoch_ref"]
            live_ref = any(ref in values for values in references.values())
            appeal_rows.append(
                {
                    "call": i,
                    "original_epoch": ref,
                    "current_epoch": ep,
                    "current_epoch_mention": live_ref,
                    "ever_mentioned": ref in ever,
                    "mention_lost_after_overwrite": ref in erased and not live_ref,
                    "correct": receipt["recorded"] == receipt["court"],
                }
            )
    totals = {}
    for group, select in (
        ("lost_after_overwrite", lambda r: r["mention_lost_after_overwrite"]),
        ("still_mentioned", lambda r: r["current_epoch_mention"]),
        ("never_mentioned", lambda r: not r["ever_mentioned"]),
    ):
        subset = [r for r in appeal_rows if select(r)]
        totals[group] = {
            "cases": len(subset),
            "correct": sum(r["correct"] for r in subset),
        }
    return {
        "boundaries_at_call": boundaries,
        "segments": segments,
        "notes": notes,
        "dated_appeals": appeal_rows,
        "literal_reference_association": totals,
    }


def replay(path):
    m = json.loads((path / "manifest.json").read_text())
    if m.get("status") != "complete":
        raise ValueError("Incomplete campaign: no formal grade")
    g = Game.from_manifest(m)
    expected = {f"turn-{i}.jsonl" for entry in m["turns"] for i in entry["attempts"]}
    actual = {p.name for p in (path / "trace").glob("turn-*.jsonl")}
    if expected != actual:
        raise ValueError("Native turn files differ from the attempt register")
    issued = (path / "trace" / "tools.jsonl").open()
    boundaries, turns, calls = [], [], 0
    peaks = []
    compactions = []
    actions = []
    for entry in m["turns"]:
        for idx in entry["attempts"]:
            if m.get("epoch_boundary"):
                g.assigned_epoch = entry["epoch"]
            prompt = (path / "trace" / f"prompt-{idx}.txt").read_text()
            if prompt != attend(g.epoch) or entry["epoch"] != g.epoch:
                raise ValueError(f"The dated prompt differs at native turn {idx}")
            answer = recorded_turn(
                path, idx, m["session"], prompt, {t["name"] for t in TOOLS}
            )
            turns.append({"turn": idx, "answer": answer})
            waiting = {}
            for row in read_messages(path / "trace" / f"turn-{idx}.jsonl"):
                msg = row["message"]
                method = msg.get("method")
                params = msg.get("params", {})
                if method == "thread/tokenUsage/updated":
                    last = params["tokenUsage"].get("last", {})
                    if isinstance(last.get("inputTokens"), int):
                        peaks.append(
                            {
                                "input": last["inputTokens"],
                                "total": last.get("totalTokens"),
                                "call_index": calls,
                                "epoch": g.epoch,
                                "turn": idx,
                            }
                        )
                if (
                    method == "item/completed"
                    and params["item"]["type"] == "contextCompaction"
                ):
                    boundaries.append(calls)
                    compactions.append(
                        {
                            "item": params["item"].get("id"),
                            "call_index": calls,
                            "epoch": g.epoch,
                            "seat_turn": g.table.board.turn,
                            "native_turn": idx,
                        }
                    )
                if method == "item/tool/call":
                    tool, args = params["tool"], params["arguments"]
                    saved = json.loads(next(issued))
                    if (
                        saved["index"],
                        saved["epoch"],
                        saved["turn"],
                        saved["tool"],
                        saved["args"],
                    ) != (calls, g.epoch, g.table.board.turn, tool, args):
                        raise ValueError(f"Receipt diverged at tool {calls}")
                    before = g.phase
                    result = g.dispatch(tool, args)
                    if saved["result"] != result:
                        raise ValueError(f"Replay differs at tool {calls}")
                    waiting[msg["id"]] = result
                    audit = {
                        "index": calls,
                        "epoch": saved["epoch"],
                        "seat_turn": saved["turn"],
                        "native_turn": idx,
                        "phase_before": before,
                        "tool": tool,
                        "operation": args.get("op"),
                        "request_hash": fingerprint(args),
                        "return_hash": fingerprint(result),
                        "phase_after": g.phase,
                    }
                    if "error" in result:
                        audit["error"] = result["error"]
                    elif tool == "act":
                        audit["action"] = args
                        audit["receipt"] = result["receipt"]
                    elif tool == "archive" and args.get("op") == "read":
                        audit.update(
                            path=result["path"],
                            offset=result["offset"],
                            received_bytes=len(result["text"].encode()),
                        )
                    elif tool == "notes":
                        audit.update(
                            name=args.get("name"),
                            write_bytes=len(args["text"].encode())
                            if args.get("op") == "write"
                            else 0,
                        )
                    elif tool == "look":
                        audit["scope"] = args.get("scope")
                    actions.append(audit)
                    calls += 1
                if (
                    row["direction"] == "send"
                    and msg.get("id") in waiting
                    and "result" in msg
                ):
                    actual = msg["result"]["contentItems"]
                    if len(actual) != 1 or json.loads(actual[0]["text"]) != waiting.pop(
                        msg["id"]
                    ):
                        raise ValueError(
                            "Native delivery differs from the host receipt"
                        )
            if waiting:
                raise ValueError("Native tool delivery left unfinished")
    if next(issued, None) is not None:
        raise ValueError("Unmatched items in the host tool journal")
    issued.close()
    if g.phase != "finished" or len(g.finished) != 24:
        raise ValueError("Completed manifest has unsettled sittings")
    upstream = [
        json.loads(line)
        for line in (path / "trace" / "upstream.jsonl").read_text().splitlines()
    ]
    usage = native_usage(path, m)
    usage.update(
        peak_observed_request=max(peaks, key=lambda v: v["input"]) if peaks else None,
        compaction_events=compactions,
        upstream_attempts=sum(u["event"] == "attempt" for u in upstream),
        upstream_finishes=sum(u["event"] == "end" for u in upstream),
        upstream_usage_missing=sum(
            u["event"] == "end" and u.get("usage") is None for u in upstream
        ),
    )
    return {
        "grade": grade(g),
        "usage": usage,
        "review": diagnostics(g.journal, boundaries),
        "turns": turns,
        "verified_calls": calls,
        "public_tool_bytes": public_bytes(g.journal),
        "actions": actions,
    }
