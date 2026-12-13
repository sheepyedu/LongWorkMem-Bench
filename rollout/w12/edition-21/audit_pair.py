"""Audit one 2.1 trial from its native records, wire receipts and frozen office."""

import argparse
from collections import Counter
import hashlib
import json
import re
from pathlib import Path
import shutil
import tempfile

from tasks.codex_trace import read_messages
from tasks.w12_review import review
from tasks.w12.desk import Desk
from tasks.w12.protocol import TOOLS
from tasks.w12.reconciliation import review_prompt, operating_prompt
from tasks.w12.run import score_run
from tasks.w12.streams import read

NAMES = {t["name"] for t in TOOLS}


def fingerprint(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def unpack(path):
    return [json.loads(row) for row in path.read_bytes().split(b"\n") if row]


def signature(name, args):
    return (name, json.dumps(args, sort_keys=True))


def codex(trace, i):
    observed = []
    texts = []
    usage = []
    compact = 0
    rows = list(read_messages(trace / f"turn-{i}.jsonl"))
    for n, row in enumerate(rows, 1):
        msg = row["message"]
        p = msg.get("params", {})
        method = msg.get("method")
        if method == "thread/tokenUsage/updated":
            usage.append(p["tokenUsage"]["last"])
        if method == "turn/start":
            expected = (
                review_prompt((i + 1) // 2) if i % 2 else operating_prompt(i // 2)
            )
            assert p["input"] == [{"type": "text", "text": expected}]
        if method != "item/completed":
            continue
        item = p["item"]
        if item["type"] == "agentMessage":
            texts.append(item["text"])
        if item["type"] == "contextCompaction":
            compact += 1
        if item["type"] == "dynamicToolCall":
            content = item["contentItems"][0]["text"]
            try:
                result = json.loads(content)
            except ValueError:
                result = {"tool_error": content}
            observed.append((n, item["tool"], item["arguments"], result))
    return len(rows), observed, texts, usage, compact


def claude(trace, i):
    observed = []
    texts = []
    upstream = []
    compact = 0
    rows = unpack(trace / f"turn-{i}.jsonl")
    native = []
    issued = {}
    answered = {}
    for row in rows:
        if row.get("subtype") == "compact_boundary":
            compact += 1
        if row.get("type") == "assistant":
            for b in row["message"]["content"]:
                if b["type"] == "text":
                    texts.append(b["text"])
                if b["type"] == "tool_use":
                    key = signature(
                        b["name"].removeprefix("mcp__station__"), b["input"]
                    )
                    native.append(key)
                    issued[b["id"]] = key
        if row.get("type") == "user":
            for b in row["message"]["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    answered[b["tool_use_id"]] = b["content"]
    assert rows[-1]["type"] == "result" and not rows[-1].get("is_error")
    log = trace / f"tools-{i}.jsonl"
    for n, row in enumerate(unpack(log) if log.exists() else [], 1):
        observed.append((n, row["tool"], row["arguments"], row["result"]))
    journal = Counter(signature(name, a) for _, name, a, _ in observed)
    # Native permissions or cancellation can refuse a request before the broker runs.
    extra = Counter(native) - journal
    assert not (journal - Counter(native))
    assert set(issued) == set(answered)
    expected = Counter(
        (signature(name, a), json.dumps(v, sort_keys=True))
        for _, name, a, v in observed
    )
    equal = 0
    persisted = 0
    native_errors = 0
    for call, blocks in answered.items():
        literal = (
            blocks[0].get("text", "")
            if isinstance(blocks, list) and blocks
            else str(blocks)
        )
        try:
            parsed = json.loads(literal)
        except ValueError:
            matched = re.search(
                r"/tool-results/([A-Za-z0-9_.-]+\.(?:txt|json))", literal
            )
            if not matched:
                assert issued[call] in extra and "No such tool available" in literal
                native_errors += 1
                continue
            attachment = trace.parent / "native/tool-results" / matched.group(1)
            content = json.loads(attachment.read_bytes())
            parsed = (
                json.loads(content[0]["text"]) if isinstance(content, list) else content
            )
            persisted += 1
        pair = issued[call], json.dumps(parsed, sort_keys=True)
        if expected[pair]:
            expected[pair] -= 1
            equal += 1
        else:
            raise ValueError(
                f"Unequal native and broker result at turn {i} for {issued[call][0]}"
            )
    assert not +expected
    upstream = [
        {
            "native_reply_matches": equal,
            "persisted_replies": persisted,
            "native_tool_errors": native_errors,
        }
    ]
    return (
        len(rows),
        observed,
        texts,
        upstream,
        compact,
        dict((str(k), v) for k, v in extra.items()),
    )


def audit_run(run, qualification, images, runtime, releases, dest):
    meta = json.loads((run / "manifest.json").read_text())
    assert meta["status"] == "complete"
    assert (
        hashlib.sha256(qualification.read_bytes()).hexdigest()
        == meta["admission_sha256"]
    )
    cert = json.loads(qualification.read_text())
    history = json.loads((run / "receipts.json").read_text())
    receipts = {e["id"]: e for e in history}
    with tempfile.TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        tmp.chmod(0o711)
        d = Desk(tmp / "replay.db")
        assert [
            d.call(e["op"], e["instruction"]) for e in history
        ] == history and d.clock()[0] == 7
        shutil.copytree(run / "desk/frozen", tmp / "desk/frozen")
        shutil.copy(run / "receipts.json", tmp / "receipts.json")
        score_run(tmp, images, runtime, cert["profit_anchors"], releases)
        score = json.loads((tmp / "score.json").read_text())
        assert score == json.loads((run / "score.json").read_text())
    trace = run / "trace"
    is_codex = meta["harness"] == "codex"
    usage = Counter()
    peak = 0
    api = 0
    compacts = 0
    windows = []
    notes = []
    checks = Counter()
    if not is_codex:
        for path in sorted(trace.glob("api-*.json")):
            row = json.loads(path.read_text())
            req = row.get("request", {})
            if req:
                assert req["model"] == meta["model"]
                assert {
                    t["function"]["name"].removeprefix("mcp__station__")
                    for t in req.get("tools", [])
                } <= NAMES
                assert not any(
                    x in json.dumps(req)
                    for x in (
                        "ppa_expert_no_precursor",
                        "gridspan-score/",
                        "operator-canary",
                    )
                )
            if "response" not in row:
                checks["provider_without_response"] += 1
                continue
            u = row["response"]["usage"]
            api += 1
            peak = max(peak, u["prompt_tokens"])
            usage.update(
                inputTokens=u["prompt_tokens"],
                outputTokens=u["completion_tokens"],
                totalTokens=u["total_tokens"],
                reasoningOutputTokens=u.get("completion_tokens_details", {}).get(
                    "reasoning_tokens", 0
                ),
                cachedInputTokens=u.get("prompt_tokens_details", {}).get(
                    "cached_tokens", 0
                ),
            )
        assert api > 0
    else:
        requests = unpack(trace / "provider-requests.jsonl")
        assert all(
            x["model"] == meta["model"] and set(x["tools"]) == NAMES for x in requests
        )
        api = len(requests)
        usage.update(json.loads((run / "usage.json").read_text()))
    for i in range(1, 13):
        r = (i + 1) // 2
        if i % 2:
            stage = "open"
        if is_codex:
            n, events, texts, updates, c = codex(trace, i)
            extra = {}
            peak = max(peak, *[u["inputTokens"] for u in updates]) if updates else peak
        else:
            n, events, texts, updates, c, extra = claude(trace, i)
            checks.update(updates[0])
            assert (trace / f"prompt-{i}.txt").read_text() == (
                review_prompt(r) if i % 2 else operating_prompt(r)
            )
        compacts += c
        listed = []
        for line, name, args, result in events:
            assert name in NAMES
            detail = {
                "line": line,
                "tool": name,
                "args_sha256": hashlib.sha256(
                    signature(name, args)[1].encode()
                ).hexdigest(),
                "result_sha256": hashlib.sha256(
                    json.dumps(result, sort_keys=True).encode()
                ).hexdigest(),
            }
            if isinstance(result, dict):
                if name == "read_stream" and "status" not in result:
                    assert result == read(
                        r, stage, args["channel"], args.get("cursor", 0)
                    )
                    checks["stream"] += 1
                if "id" in result:
                    assert receipts[result["id"]] == result
                    checks["business"] += 1
                    detail.update(
                        receipt=result["id"],
                        accepted=result.get("accepted"),
                        lawful=result.get("lawful"),
                    )
                    if name == "dispatch_and_storage" and r == 5 and result["accepted"]:
                        stage = "delivery"
                if name == "shell":
                    detail.update(
                        exit_code=result.get("exit_code"),
                        stderr_bytes=len(result.get("stderr", "").encode()),
                    )
            listed.append(detail)
        windows.append(
            dict(
                turn=i,
                window=r,
                lines=n,
                tools=listed,
                compactions=c,
                native_only_calls=extra,
                trace_sha256=fingerprint(trace / f"turn-{i}.jsonl"),
            )
        )
        notes.append(dict(turn=i, messages=texts))
    data = dict(
        harness=meta["harness"],
        model=meta["model"],
        version=meta["cli"],
        started=meta["started_at"],
        ended=meta["ended_at"],
        score=score["contract"],
        profit=score["cashbook"]["net_usd"],
        calc=score["calc"],
        audit_status=score["audit_status"],
        peak_input=peak,
        compactions=compacts,
        provider_responses=api,
        usage=dict(usage),
        windows=windows,
        receipts=len(history),
        verified=checks,
        seals=[x["sealed_by_operator"] for x in meta["turns"]],
    )
    try:
        audit = json.loads(
            (run / "desk/frozen/dispatch_audit.json").read_text(encoding="utf-8-sig")
        )
    except (ValueError, OSError, UnicodeError, RecursionError):
        audit = {}
    second, details = review(
        history,
        score["cashbook"],
        audit,
        score["calc"],
        *cert["profit_anchors"],
        releases,
    )
    assert all(
        second["modules"][m] == score["contract"]["modules"][m]
        for m in ("M1", "M2", "M3")
    )
    data["reviewed_contract"] = {**details, **second}
    dest.write_text(json.dumps(data, indent=2) + "\n")
    (run / "audited-messages.json").write_text(json.dumps(notes, indent=2) + "\n")
    print(meta["model"], data["score"]["total"], api, peak, compacts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for a in ("run", "qualification", "images", "runtime", "releases", "dest"):
        p.add_argument(a, type=Path)
    audit_run(**vars(p.parse_args()))
