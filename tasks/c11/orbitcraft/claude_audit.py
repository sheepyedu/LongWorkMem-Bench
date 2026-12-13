"""Reconcile Claude Code events, actual API payloads and Docker receipts."""

from collections import Counter, defaultdict
from pathlib import Path
import argparse, gzip, json, sqlite3
from .claude import NAME, MODEL, inspect_wire
from .host.desk import clean_public
from .host.artifacts import sha, tree_hash
from .author.contract import ITEMS, final_scores


def audit(run, *, model=MODEL):
    run = run.resolve()
    trace = run / "trace"
    meta = json.loads((run / "run.json").read_bytes())
    assert meta["status"] == "sealed" and len(meta["turns"]) == 5
    if meta.get("model", MODEL) != model:
        raise ValueError("The run model differs from the expected model")
    requests = sorted(trace.glob("api-*.json"), key=lambda p: int(p.stem[4:]))
    usage = Counter()
    calls = {}
    rejected = {}
    wire_returns = defaultdict(set)
    previews = set()
    api_errors = []
    summaries = []
    prompts_seen = {}
    prompts = {i: (trace / f"prompt-{i}.txt").read_text() for i in range(1, 6)}
    per = defaultdict(Counter)
    peak = 0
    missing_cache = []
    missing_usage = []
    response_ids = set()
    flags = []
    visible_calls = set()
    for index, p in enumerate(requests, 1):
        row = json.loads(p.read_bytes())
        assert row["n"] == index
        meter = per[row["turn"]]
        meter["attempts"] += 1
        if row.get("end") is not None:
            meter["recorded_request_seconds"] += row["end"] - row["start"]
        payload = row.get("request")
        if payload:
            clean_public(payload)
            inspect_wire(json.dumps(payload).encode())
            assert payload["model"] == model
            users = [m["content"] for m in payload["messages"] if m["role"] == "user"]
            attendance = row["turn"]
            if attendance not in prompts_seen and any(
                prompts[attendance] in txt for txt in users
            ):
                prompts_seen[attendance] = index
            for rec in summaries:
                if rec["adopted"] is None and any(rec["body"] in txt for txt in users):
                    rec["adopted"] = index
            for msg in payload["messages"]:
                if msg["role"] == "tool":
                    wire_returns[msg["tool_call_id"]].add(msg["content"])
        if row.get("status") != 200:
            api_errors.append(
                [index, row.get("failure_kind") or "no completed receipt"]
            )
            meter["failed_or_unconfirmed"] += 1
            if row.get("end") is not None:
                meter["failed_request_seconds"] += row["end"] - row["start"]
        if not row.get("response"):
            missing_usage.append(index)
            continue
        reply = row["response"]
        assert reply["model"] == model
        assert reply["id"] not in response_ids
        response_ids.add(reply["id"])
        stats = reply["usage"]
        meter["usage_receipts"] += 1
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage[k] += stats[k]
            meter[k] += stats[k]
        cached = (stats.get("prompt_tokens_details") or {}).get("cached_tokens")
        if cached is None:
            missing_cache.append(index)
        else:
            usage["cached_input"] += cached
            meter["cached_input"] += cached
        if row.get("status") != 200:
            continue
        peak = max(peak, stats["prompt_tokens"])
        message = reply["choices"][0]["message"]
        body = message.get("content") or ""
        if (
            "<summary>" in body
            and "</summary>" in body
            and not message.get("tool_calls")
        ):
            summary = body.rsplit("<summary>", 1)[1].split("</summary>", 1)[0].strip()
            if summary:
                summaries.append(
                    dict(request=index, stage=row["turn"], body=summary, adopted=None)
                )
        for c in message.get("tool_calls") or []:
            calls[c["id"]] = (
                c["function"]["name"],
                json.loads(c["function"]["arguments"]),
            )
    native_file = run / "native" / (meta["session"] + ".jsonl")
    native_counts = Counter()
    for line in native_file.open("rb"):
        row = json.loads(line)
        native_counts[(row.get("type"), row.get("subtype"))] += 1
    actions = []
    turns = []
    compacts = 0
    db = sqlite3.connect(
        (run / "receipts/actions.sqlite").as_uri() + "?mode=ro", uri=True
    )
    try:
        seals = {
            stage: (source, binary)
            for stage, source, binary in db.execute(
                "SELECT stage, source, binary FROM freezes"
            )
        }
    finally:
        db.close()
    assert set(seals) == set(range(1, 6))
    for i in range(1, 6):
        journal_file = trace / f"tools-{i}.jsonl"
        journal = (
            list(map(json.loads, journal_file.open("rb")))
            if journal_file.exists()
            else []
        )
        by_command = defaultdict(list)
        for j, x in enumerate(journal, 1):
            by_command[x["command"]].append((j, x))
        events = list(map(json.loads, (trace / f"turn-{i}.jsonl").open("rb")))
        before_compaction = compacts
        result = []
        returns = {}
        error_returns = set()
        for line, e in enumerate(events, 1):
            if e.get("session_id"):
                assert e["session_id"] == meta["session"]
            if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
                compacts += 1
            if e.get("type") == "result":
                result.append(e["result"])
            blocks = e.get("message", {}).get("content", [])
            for b in blocks if isinstance(blocks, list) else []:
                if b.get("type") == "tool_result":
                    returns[b["tool_use_id"]] = b["content"]
                    if b.get("is_error"):
                        error_returns.add(b["tool_use_id"])
                if b.get("type") != "tool_use":
                    continue
                cid = b["id"]
                assert calls.get(cid) == (b["name"], b["input"])
                visible_calls.add(cid)
                if b["name"] != NAME or set(b["input"]) != {"command"}:
                    rejected[cid] = dict(stage=i, line=line, name=b["name"])
                    continue
                c = b["input"]["command"]
                if not by_command[c]:
                    flags.append([i, line, "tool request without desk execution"])
                    continue
                j, x = by_command[c].pop(0)
                actions.append(
                    dict(
                        stage=i,
                        action=j,
                        native_line=line,
                        call=cid,
                        exit=x["exit"],
                        command=c,
                        output=x["output"],
                        shown=x["shown"],
                    )
                )
        for cid, rec in rejected.items():
            if rec["stage"] == i:
                assert cid in error_returns
                rec["message"] = returns[cid]
        timed_out = meta["turns"][i - 1].get("termination") == "operator_time_budget"
        assert all(not v for v in by_command.values())
        if len(result) != 1 and not (timed_out and not result):
            raise ValueError(f"Attendance {i} has {len(result)} final replies")
        stage = json.loads((run / "stages" / f"{i}.json").read_bytes())
        assert (
            sha(run / "source" / (stage["source_sha256"] + ".tar.gz"))
            == stage["source_sha256"]
        )
        assert seals[i] == (stage["source_sha256"], stage["binary_sha256"])
        if stage["binary_sha256"]:
            assert tree_hash(run / "releases" / f"r{i}") == stage["binary_sha256"]
        turns.append(
            dict(
                stage=i,
                lines=len(events),
                calls=len(journal),
                requests=per[i]["attempts"],
                usage=dict(per[i]),
                compactions=compacts - before_compaction,
                nonzero_shell_exits=sum(row["exit"] != 0 for row in journal),
                reply=result[0] if result else None,
                termination=meta["turns"][i - 1].get("termination", "returned"),
                implicit=stage["implicit"],
            )
        )
        for x in (a for a in actions if a["stage"] == i):
            cid = x["call"]
            expected = dict(exit_code=x["exit"], output=x["shown"])
            if cid not in returns:
                if not timed_out:
                    raise ValueError(f"Missing participant tool result at {cid}")
                flags.append([i, cid, "no recorded result before attendance cutoff"])
                continue
            block = returns[cid]
            content = block[0]["text"] if isinstance(block, list) else block
            for body in {content} | wire_returns[cid]:
                if body.startswith("<persisted-output>"):
                    blob = run / "native/tool-results" / (cid + ".json")
                    raw = json.loads(blob.read_bytes())
                    assert json.loads(raw[0]["text"]) == expected
                    assert (cid + ".json") in body
                    previews.add(cid)
                elif body.startswith("[Old tool result content cleared]"):
                    continue
                elif json.loads(body) != expected:
                    raise ValueError(f"Tool receipt differs at {cid}")
            if not wire_returns[cid]:
                flags.append(
                    [i, cid, "tool result absent from subsequent API requests"]
                )
    if set(calls) != visible_calls:
        flags.append(["provider_only_tool_ids", sorted(set(calls) - visible_calls)])
    grade = json.loads((run / "evaluation/grade.json").read_bytes())
    assert final_scores({x["item"]: x["fraction"] for x in grade["checks"]}) == grade
    evidence = json.loads((run / "evaluation/item-evidence.json").read_bytes())
    assert set(evidence) == {item.name for item in ITEMS}
    counts = Counter()
    for f in (run / "evaluation/measurements").glob("*/verified.json"):
        obs = json.loads(f.read_bytes())
        with gzip.open(f.parent / "native.json.gz", "rt") as stream:
            raw = json.load(stream)
        assert all(raw[k] == obs[k] for k in ("exit", "oom", "timeout"))
        counts[
            "legal" if obs["final"]["valid"] else obs["final"].get("reason", "unknown")
        ] += 1
    dest = run / "audit"
    dest.mkdir(exist_ok=True)
    with (dest / "all-actions.jsonl").open("w") as stream:
        for x in actions:
            print(json.dumps(x, ensure_ascii=False), file=stream)
    summary = dict(
        turns=turns,
        usage=usage,
        peak=peak,
        requests=len(requests),
        api_errors=api_errors,
        missing_cache=missing_cache,
        missing_usage=missing_usage,
        delivered_prompts=prompts_seen,
        adopted_summaries=[
            {k: v for k, v in rec.items() if k != "body"} for rec in summaries
        ],
        rejected_tool_calls=rejected,
        persisted_previews=sorted(previews),
        tool_calls=len(actions),
        compactions=compacts,
        native_events=sum(native_counts.values()),
        native_types={str(k): v for k, v in native_counts.items()},
        flags=flags,
        measurements=counts,
        score=grade["score"],
    )
    (dest / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--model", default=MODEL)
    a = p.parse_args()
    print(json.dumps(audit(a.run, model=a.model)))
