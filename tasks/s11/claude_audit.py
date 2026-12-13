"""Audit every native and upstream decision against host-owned Grayhaven receipts."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path

from tasks.codex_trace import read_messages
from tasks.s4.audit import content
from tasks.s9.claude_audit import native_turn, player_block_hashes
from tasks.w1.gateway import MODEL
from .claims import inspect as inspect_references
from .claude import CATALOG, check_wire
from .replay import replay, require
from .run import digest, packed, write
from .seat import BRIEF, TOOLS
from .verify_entries import verify


def check_campaign(root):
    town, score = replay(root)
    m = json.loads((root / "manifest.json").read_text())
    require(
        m["model"] == MODEL
        and m["harness"] == "claude-code"
        and m["direct_response"] is True,
        "Wrong native harness",
    )
    trace = root / "trace"
    require(
        digest(TOOLS)
        == m["catalog_sha256"]
        == digest(json.loads((trace / "player-tools.json").read_text())),
        "Changed tools",
    )
    journal = list(read_messages(trace / "actions.jsonl"))
    windows = []
    failures = []
    boundaries = []
    missing = defaultdict(list)
    usage = Counter()
    request_ids = set()
    block_counts = Counter()
    adoptions = []
    native = root / "native" / (m["thread"] + ".jsonl")
    saved_session = list(read_messages(native))
    compact_texts = [
        content(e["message"]["content"])
        for e in saved_session
        if e.get("isCompactSummary")
    ]
    uses = [None] * len(compact_texts)
    previous = cursor = 0
    records = []
    for w in m["windows"]:
        i = w["index"]
        path = trace / f"turn-{i}.jsonl"
        calls, results, texts, terminal, compacts, size, blocks = native_turn(
            path, m, catalog=CATALOG
        )
        block_counts.update(blocks)
        require(
            len(terminal) == 1
            and not terminal[0].get("is_error")
            and terminal[0].get("result") == w["reply"],
            f"Bad terminal {i}",
        )
        boundaries.extend({"window": i, "metadata": c} for c in compacts)
        first, last = w["first_request"], w["last_request"]
        require(first == previous + 1 and last >= first, f"Request sequence {i}")
        previous = last
        prompt = (trace / f"prompt-{i}.txt").read_text()
        seen = False
        from_provider = {}
        wire_text = {}
        wire_receipts = defaultdict(set)
        for n in range(first, last + 1):
            api = trace / f"api-{n:04}.json"
            raw = api.read_bytes()
            rec = json.loads(raw)
            require((rec["n"], rec["turn"]) == (n, i), f"Wrong request {n}")
            q = rec["request"]
            check_wire(packed(q).encode())
            require(
                q["model"] == MODEL
                and q.get("thinking") == {"type": "disabled"}
                and str(root.resolve()) not in packed(q),
                f"Invalid request {n}",
            )
            messages = q["messages"]
            if q.get("tools"):
                require(
                    any(
                        BRIEF in content(v.get("content"))
                        for v in messages
                        if v["role"] == "system"
                    ),
                    f"Brief missing {n}",
                )
            for msg in messages:
                body = content(msg.get("content"))
                if msg["role"] == "user":
                    seen |= prompt in body
                    for summary in adoptions:
                        if summary["adopted_in"] is None and summary["text"] in body:
                            summary["adopted_in"] = n
                if msg["role"] == "tool" and msg.get("tool_call_id") in calls:
                    wire_receipts[msg["tool_call_id"]].add(body)
            record = {
                "request": n,
                "window": i,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "status": rec.get("status"),
            }
            records.append(record)
            reply = rec.get("response")
            if not reply:
                failures.append([n, rec.get("status"), rec.get("failure_kind")])
                missing["provider_receipts"].append(n)
                continue
            require(
                reply["model"] == MODEL and reply["id"] not in request_ids,
                f"Wrong or repeated response {n}",
            )
            request_ids.add(reply["id"])
            u = reply.get("usage") or {}
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if k in u:
                    usage[k] += u[k]
                    record[k] = u[k]
                else:
                    missing[k].append(n)
            if all(
                k in u for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            ):
                require(
                    u["prompt_tokens"] + u["completion_tokens"] == u["total_tokens"],
                    f"Inconsistent charge {n}",
                )
            cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
            if cached is None:
                missing["cached_tokens"].append(n)
            else:
                usage["cached_tokens"] += cached
            msg = reply["choices"][0]["message"]
            for j, wording in enumerate(compact_texts):
                if (
                    uses[j] is None
                    and wording
                    and any(
                        wording in content(qm.get("content"))
                        for qm in messages
                        if qm["role"] == "user"
                    )
                ):
                    uses[j] = {
                        "request": n,
                        "window": i,
                        "sha256": hashlib.sha256(wording.encode()).hexdigest(),
                    }
            body = content(msg.get("content"))
            if reply["id"] in texts:
                wire_text[reply["id"]] = body
            elif (
                "<summary>" in body
                and "</summary>" in body
                and not msg.get("tool_calls")
            ):
                summary = (
                    body.rsplit("<summary>", 1)[-1].split("</summary>", 1)[0].strip()
                )
                if summary:
                    adoptions.append(
                        dict(request=n, window=i, text=summary, adopted_in=None)
                    )
            for c in msg.get("tool_calls") or []:
                require(
                    c["id"] not in from_provider,
                    f"Unexpected provider call {n}",
                )
                try:
                    args = json.loads(c["function"]["arguments"])
                except json.JSONDecodeError:
                    require(
                        rec.get("failure_kind")
                        in ("invalid_tool_arguments", "truncated_tool_arguments"),
                        f"Unrecorded malformed tool {n}",
                    )
                    continue
                from_provider[c["id"]] = (c["function"]["name"], args)
        require(
            seen and calls == from_provider,
            f"Player prompt or native/provider tools differ {i}",
        )
        for ident, parts in texts.items():
            require(
                ident in wire_text
                and "".join(parts).strip() == wire_text[ident].strip(),
                f"Different assistant text {i}",
            )
        batch = journal[cursor : w["last_seq"]]
        cursor = w["last_seq"]
        host = Counter(digest([r["tool"], r["args"], r["result"]]) for r in batch)
        client_errors = []
        unseen_returns = []
        rendered = []
        saved_results = []
        for ident, (tool, args) in calls.items():
            val, err = results[ident]
            if tool not in CATALOG:
                require(
                    err and "No such tool available" in val and tool in val,
                    f"Unadvertised tool was not blocked by Claude Code {i}",
                )
            if err:
                client_errors.append(dict(tool=tool, args=args, error=val))
                continue
            if val.lstrip().startswith(("{", "[")):
                value = json.loads(val)
            else:
                match = re.search(
                    r"/tool-results/([A-Za-z0-9_.-]+?\.(?:txt|json))\b", val
                )
                require(
                    match and "saved" in val.lower(),
                    f"Unrecognized native tool rendering {i}",
                )
                saved = root / "native/tool-results" / match[1]
                require(
                    saved.is_file() and not saved.is_symlink(),
                    f"Missing native tool body {i}",
                )
                value = json.loads(saved.read_text())
                opening = json.loads(prompt.splitlines()[-1])
                saved_results.append(
                    dict(
                        tool=tool,
                        call=ident,
                        sha256=hashlib.sha256(saved.read_bytes()).hexdigest(),
                        duplicates_current_prompt=value == opening,
                    )
                )

            key = digest([tool.removeprefix("mcp__table__"), args, value])
            require(host[key] > 0, f"Unbacked native result {i}")
            host[key] -= 1
            if ident not in wire_receipts:
                unseen_returns.append(ident)
            elif all(val != v for v in wire_receipts[ident]):
                rendered.append(ident)
        require(not any(host.values()), f"Unobserved engine actions {i}")
        settlements = [
            r
            for r in batch
            if r["tool"] in ("act", "final_deduction") and "error" not in r["result"]
        ]
        require(len(settlements) <= 1, f"Repeated settlement {i}")
        windows.append(
            dict(
                window=i,
                events=size,
                requests=[first, last],
                compactions=len(compacts),
                messages=[s for group in texts.values() for s in group],
                reply=w["reply"],
                client_errors=client_errors,
                implicit=not settlements,
                changed_return_renderings=rendered,
                redirected_to_file=saved_results,
                unseen_returns_in_same_window=unseen_returns,
                receipt_sequence=[r["seq"] for r in batch],
                rejected_actions=[r["seq"] for r in batch if "error" in r["result"]],
            )
        )
    require(
        previous == len(list(trace.glob("api-*.json"))) and cursor == len(journal),
        "Trailing provider or game evidence",
    )
    require(
        all(e.get("sessionId") == m["thread"] for e in saved_session),
        "Mixed native sessions",
    )
    durable = Counter(player_block_hashes(saved_session))
    require(
        all(durable[k] >= v for k, v in block_counts.items()),
        "Durable native transcript disagrees",
    )
    return dict(
        score=score,
        independent=verify(root, m, journal, score),
        references=inspect_references(root, m, town),
        windows=windows,
        usage=dict(usage),
        missing_usage=dict(missing),
        native_compactions=boundaries,
        native_summary_uses=uses,
        adoptions=[{k: v for k, v in s.items() if k != "text"} for s in adoptions],
        failures=failures,
        requests=records,
        native_sha256=hashlib.sha256(native.read_bytes()).hexdigest(),
    )


def audit(root):
    try:
        return check_campaign(root)
    except (
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        IndexError,
        UnicodeError,
    ) as exc:
        raise ValueError(f"Invalid or incomplete Claude evidence: {exc}") from exc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    result = audit(args.run)
    write(args.run / "audit.json", result)
    print(result["score"]["total"], result["usage"])
