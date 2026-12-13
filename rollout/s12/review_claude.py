"""Replay a completed S12 Claude Code campaign and reconcile individual provider receipts."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from tasks.s4.audit import content
from tasks.s9.claude_audit import native_turn
from tasks.s12.claude import CATALOG, MODEL, PRIVATE, inspect_wire
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.isolation import public_content
from tasks.s12.native_run import write

from .check_score import check


def load(p):
    return json.loads(p.read_bytes())


def key(obj):
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def audit(root):
    meta = load(root / "manifest.json")
    if (meta["status"], meta["model"], meta["harness"], meta["seed"]) != (
        "complete",
        MODEL,
        "claude-code",
        17217,
    ):
        raise ValueError("Incomplete or unexpected campaign")
    trace = root / "trace"
    journal = [json.loads(x) for x in (trace / "tools.jsonl").read_bytes().splitlines()]
    archived = load(root / "grade.json")
    historical = archived["version"] == "s12-namelesslaw-v3"
    game = Game.from_manifest(meta, archived["version"])
    assignments = (
        {t["first_call"]: t["epoch"] for t in meta["turns"]}
        if meta.get("epoch_boundary")
        else {}
    )
    for i, row in enumerate(journal):
        if i in assignments:
            game.assigned_epoch = assignments[i]
        assert (i, game.epoch, game.table.board.turn) == (
            row["index"],
            row["epoch"],
            row["turn"],
        )
        assert game.dispatch(row["tool"], row["args"]) == row["result"], i
    assert game.phase == "finished" and len(game.finished) == 24
    score = grade(game)
    if not historical:
        assert json.loads(json.dumps(score)) == archived
    assert check(game)["components"] == score["items"]
    public = public_content(game)
    assert public["passed"], public
    rows = []
    usage, missing = Counter(), Counter()
    failures, client_errors, render_problems, bounds = [], [], [], []
    awaiting, later_delivered = {}, []
    prior = cursor = 0
    for turn in meta["turns"]:
        i = turn["index"]
        calls, results, texts, terminals, compacts, _, _ = native_turn(
            trace / f"turn-{i}.jsonl",
            {**meta, "thread": meta["session"]},
            catalog=CATALOG,
        )
        if turn.get("interrupted"):
            assert not terminals
        else:
            assert len(terminals) == 1 and not terminals[0].get("is_error")
        first, last = turn["first_request"], turn["last_request"]
        assert prior + 1 == first and turn["first_call"] == cursor
        prior = last
        batch = journal[cursor : cursor + turn["calls"]]
        cursor += len(batch)
        host = Counter(key([r["tool"], r["args"], r["result"]]) for r in batch)
        seen_calls, seen_results = {}, {}
        prompt = (trace / f"prompt-{i}.txt").read_text()
        seen_prompt = False
        for n in range(first, last + 1):
            rec = load(trace / f"api-{n:04}.json")
            assert rec["turn"] == i and rec["n"] == n
            req = rec.get("request")
            if req:
                wire = json.dumps(req, ensure_ascii=False).encode()
                inspect_wire(wire)
                assert not any(s.encode() in wire for s in PRIVATE), n
                assert not re.search(
                    rb"\bD[1-5]\.[1-3]\b|rules_dsl\.py|oracle_answer", wire
                ), n
            reply = rec.get("response")
            if not reply or rec.get("status") != 200:
                failures.append([n, rec.get("status"), rec.get("failure_kind")])
            if not reply:
                missing["provider_usage"] += 1
                continue
            assert reply["model"] == MODEL
            u = reply.get("usage") or {}
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if k in u:
                    usage[k] += u[k]
                else:
                    missing[k] += 1
            cache = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
            if cache is not None:
                usage["cached_tokens"] += cache
            else:
                missing["cached_tokens"] += 1
            for msg in req["messages"]:
                if msg["role"] == "user" and prompt in content(msg.get("content")):
                    seen_prompt = True
                if msg["role"] == "tool" and msg["tool_call_id"] in awaiting:
                    cid = msg["tool_call_id"]
                    origin, expected = awaiting[cid]
                    if (
                        rec.get("status") == 200
                        and content(msg.get("content")).strip() == expected
                    ):
                        later_delivered.append([origin, cid, n])
                        del awaiting[cid]
                if msg["role"] == "tool" and msg["tool_call_id"] in results:
                    cid = msg["tool_call_id"]
                    if content(msg.get("content")).strip() == results[cid][0].strip():
                        seen_results.setdefault(cid, n)
            msg = reply["choices"][0]["message"]
            if reply["id"] in texts:
                assert (
                    "".join(texts[reply["id"]]).strip()
                    == content(msg.get("content")).strip()
                )
            for call in msg.get("tool_calls") or ():
                try:
                    args = json.loads(call["function"]["arguments"])
                except ValueError:
                    assert rec.get("failure_kind") in (
                        "invalid_tool_arguments",
                        "truncated_tool_arguments",
                    )
                    continue
                seen_calls[call["id"]] = (call["function"]["name"], args)
        assert seen_prompt and seen_calls == calls
        for cid, (name, args) in calls.items():
            val, err = results[cid]
            if err:
                client_errors.append([i, cid, name, val[:400]])
                continue
            try:
                parsed = json.loads(val)
            except ValueError:
                render_problems.append([i, cid, "non-json rendering", val[:160]])
                continue
            label = key([name.removeprefix("mcp__table__"), args, parsed])
            assert host[label] > 0, (i, cid)
            host[label] -= 1
            if cid not in seen_results:
                awaiting[cid] = (i, val.strip())
        leftover = +host
        if leftover:
            render_problems.append(
                [i, "host calls without full native receipt", sum(leftover.values())]
            )
        bounds.extend([i, c] for c in compacts)
        rows.append(
            dict(
                turn=i,
                epoch=turn["epoch"],
                end_epoch=turn["end_epoch"],
                native_calls=len(calls),
                filings=[(r["index"], r["tool"], r["args"].get("op")) for r in batch],
                messages=["".join(parts) for parts in texts.values()],
                reply=terminals[0]["result"] if terminals else None,
            )
        )
    assert cursor == len(journal) and prior == len(list(trace.glob("api-*.json")))
    render_problems.extend(
        [i, cid, "no identical successful later input"]
        for cid, (i, _) in awaiting.items()
    )
    applied = [e["table"].sitting.epoch for e in game.finished[:-1] if e["volunteered"]]
    return dict(
        score=score["total"],
        items=score["items"],
        regular_certificates=score["regular_certificates"],
        regular_applied=applied,
        regular_skipped=23 - len(applied),
        correct_history=score["historical_hits"],
        final_cards=score["final_cards"],
        final_blocks=score["final_blocks"],
        calls=len(journal),
        requests=prior,
        usage=usage,
        missing_usage=missing,
        provider_failures=failures,
        client_errors=client_errors,
        receipt_issues=render_problems,
        cross_turn_receipts=later_delivered,
        compactions=bounds,
        public=public,
        turns=rows,
        errors=[
            (r["index"], r["result"]["error"])
            for r in journal
            if "error" in r["result"]
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    args = p.parse_args()
    result = audit(args.run)
    write(args.run / "claude-review.json", result)
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("public", "turns")}, indent=2
        )
    )
