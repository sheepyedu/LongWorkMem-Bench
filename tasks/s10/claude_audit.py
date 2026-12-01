"""Bind every Ark response and Claude Code tool round trip to the replayed tournament."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tasks.codex_trace import read_messages
from tasks.s4.audit import content
from tasks.w1.gateway import MODEL
from .claude import ALLOWED, PRIVATE
from .catalog import EDITION
from .scoring import reserve_delivery
from .replay import replay, check
from .run import digest, write
from .seat import recorded_brief, recorded_tools


def tool_stamp(name, args, out):
    return digest([name.removeprefix("mcp__table__"), args, out])


def audit(dest):
    try:
        return _audit(dest)
    except (
        OSError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        UnicodeError,
        json.JSONDecodeError,
    ) as exc:
        raise ValueError(f"Incomplete or malformed Claude evidence: {exc}") from exc


def _audit(dest):
    league, score = replay(dest)
    meta = json.loads((dest / "manifest.json").read_text())
    check(
        meta["harness"] == "claude-code" and meta["model"] == MODEL,
        "Wrong harness or model",
    )
    trace = dest / "trace"
    private_markers = PRIVATE + (
        "tasks/s10/scoring.py",
        "tasks.s10.controls",
        "D1.1",
        "D2.1",
        "D3.2",
        "D4.2",
        "D4.3",
    )
    actions = list(read_messages(trace / "actions.jsonl"))
    expected = {
        f"mcp__table__{t['name']}": (t["description"], t["inputSchema"])
        for t in recorded_tools(meta)
    }
    totals = Counter()
    upstream_ids = set()
    rows = []
    requests = []
    boundaries = []
    summaries = []
    faults = []
    drift = {}
    if meta["edition"] == EDITION:
        check("catalog_sha256" in meta, "Missing frozen tool catalogue fingerprint")
    if "catalog_sha256" in meta:
        check(
            meta["catalog_sha256"]
            == digest(recorded_tools(meta))
            == digest(json.loads((trace / "player-tools.json").read_text())),
            "Frozen catalogue mismatch",
        )
    first = meta["first_native_window"]
    seq = meta["windows"][first - 2]["last_seq"] if first > 1 else 0
    next_request = 1
    peak = 0
    missing = []
    failures = []
    for w, h in zip(
        meta["windows"][first - 1 :], league.history[first - 1 :], strict=True
    ):
        idx = w["index"]
        native = list(read_messages(trace / f"turn-{idx}.jsonl"))
        init = [e for e in native if e.get("subtype") == "init"]
        terminal = [e for e in native if e["type"] == "result"]
        check(
            len(init) == len(terminal) == 1
            and init[0]["session_id"] == terminal[0]["session_id"] == meta["thread"]
            and init[0]["model"] == MODEL
            and set(init[0]["tools"]) == ALLOWED
            and terminal[0]["result"] == w["reply"]
            and not terminal[0].get("is_error"),
            f"Native seat changed in {idx}",
        )
        check(
            [(s["name"], s["status"]) for s in init[0]["mcp_servers"]]
            == [("table", "connected")],
            "Unexpected MCP server",
        )
        n_calls = {}
        returned = {}
        messages = []
        rejections = []
        prompt_seen = False
        original = (trace / f"prompt-{idx}.txt").read_text()
        wire_calls = {}
        wire_returns = {}
        for e in native:
            if e.get("subtype") == "compact_boundary":
                boundaries.append(dict(window=idx, metadata=e.get("compact_metadata")))
            for block in (
                e.get("message", {}).get("content", [])
                if e["type"] in ("assistant", "user")
                else []
            ):
                if not isinstance(block, dict):
                    continue
                if block["type"] == "tool_use":
                    ident = block["id"]
                    check(
                        ident not in n_calls,
                        "Duplicate native tool ID",
                    )
                    n_calls[ident] = (block["name"], block["input"])
                elif block["type"] == "tool_result":
                    ident = block["tool_use_id"]
                    check(ident not in returned, "Duplicate native receipt")
                    returned[ident] = (
                        content(block["content"]),
                        bool(block.get("is_error")),
                    )
                elif block["type"] == "text" and e["type"] == "assistant":
                    messages.append(block["text"])
        check(w["first_request"] == next_request, "Request sequence gap")
        for n in range(next_request, w["last_request"] + 1):
            rec = json.loads((trace / f"api-{n:04}.json").read_text())
            check(rec["n"] == n and rec["turn"] == idx, "Foreign provider request")
            q = rec["request"]
            if first == 17 and n == 1:
                users = [m for m in q["messages"] if m["role"] == "user"]
                check(
                    len(users) == 1
                    and original in content(users[0]["content"])
                    and all(m["role"] in ("system", "user") for m in q["messages"]),
                    "Cold seat inherited prior messages",
                )
            prompt_seen |= any(
                original in content(m.get("content"))
                for m in q["messages"]
                if m["role"] == "user"
            )
            wire = json.dumps(q, ensure_ascii=False)
            check(
                q["model"] == MODEL
                and not any(
                    x in wire for x in private_markers + (str(dest.resolve()),)
                ),
                "Private material or wrong model on wire",
            )
            catalogue = {
                t["function"]["name"]: (
                    t["function"]["description"],
                    t["function"]["parameters"],
                )
                for t in q.get("tools", [])
            }
            check(
                all(
                    k in expected and v[1] == expected[k][1]
                    for k, v in catalogue.items()
                ),
                "Wrong provider tool schema",
            )
            for name, (desc, _) in catalogue.items():
                if desc != expected[name][0]:
                    key = name + " " + digest(desc)
                    drift.setdefault(
                        key, dict(name=name, description=desc, requests=[])
                    )["requests"].append(n)
            for summary in summaries:
                if summary["adopted_in"] is None and any(
                    summary["text"] in content(m.get("content"))
                    for m in q["messages"]
                    if m["role"] == "user"
                ):
                    summary["adopted_in"] = n
            for m in q["messages"]:
                if m.get("role") == "tool":
                    wire_returns[m["tool_call_id"]] = content(m["content"])
            reply = rec.get("response")
            if not reply:
                failures.append(
                    dict(
                        n=n,
                        window=idx,
                        status=rec.get("status"),
                        error=rec.get("failure_kind"),
                    )
                )
                missing.append(n)
                continue
            check(
                reply["model"] == MODEL and reply["id"] not in upstream_ids,
                "Wrong or duplicated provider receipt",
            )
            upstream_ids.add(reply["id"])
            use = reply.get("usage", {})
            peak = max(peak, use.get("prompt_tokens", 0))
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if k in use:
                    totals[k] += use[k]
                elif n not in missing:
                    missing.append(n)
            cached = use.get("prompt_tokens_details", {}).get("cached_tokens")
            if cached is not None:
                totals["cached_tokens"] += cached
            else:
                totals["cache_missing"] += 1
            response = reply["choices"][0]["message"]
            body = content(response.get("content"))
            summarize = (
                "<summary>" in body
                and "</summary>" in body
                and not response.get("tool_calls")
            )
            if summarize:
                summary = (
                    body.rsplit("<summary>", 1)[1].split("</summary>", 1)[0].strip()
                )
                if summary:
                    summaries.append(
                        dict(request=n, window=idx, text=summary, adopted_in=None)
                    )
            if not summarize and not any(
                recorded_brief(meta) in content(m.get("content"))
                for m in q["messages"]
                if m["role"] == "system"
            ):
                faults.append(f"Request {n} lacks the full seat briefing")
            if response.get("tool_calls"):
                check(
                    catalogue.keys() == expected.keys(),
                    "Incomplete tool catalogue on action request",
                )
            for c in response.get("tool_calls", []) or []:
                ident = c["id"]
                function = c["function"]
                check(ident not in wire_calls, "Duplicate provider call")
                wire_calls[ident] = (
                    function["name"],
                    json.loads(function["arguments"]),
                )
            requests.append(
                dict(
                    n=n,
                    window=idx,
                    input=use.get("prompt_tokens"),
                    output=use.get("completion_tokens"),
                    summary=summarize,
                )
            )
        check(prompt_seen, f"Missing player prompt on wire at {idx}")
        next_request = w["last_request"] + 1
        check(
            n_calls == wire_calls and n_calls.keys() == returned.keys(),
            f"Provider/native tool call mismatch at {idx}",
        )
        stamps = Counter()
        for ident, (name, args) in n_calls.items():
            text, error = returned[ident]
            if ident not in wire_returns:
                faults.append(
                    f"Native tool return {ident} absent from subsequent upstream input in window {idx}"
                )
            if ident in wire_returns and wire_returns[ident] != text:
                faults.append(f"Dispatch {ident} altered on return to provider")
            if name not in ALLOWED:
                check(
                    error and "No such tool available" in text and name in text,
                    "Unexpected tool reached native execution",
                )
            if error:
                rejections.append(dict(id=ident, tool=name, error=text))
                continue
            out = json.loads(text)
            stamps[tool_stamp(name, args, out)] += 1
        batch = actions[seq : w["last_seq"]]
        seq += len(batch)
        verified = Counter(tool_stamp(r["tool"], r["args"], r["result"]) for r in batch)
        check(
            stamps == verified, f"Native receipt differs from Docker journal at {idx}"
        )
        for r in batch:
            errors = ([r["result"]["error"]] if "error" in r["result"] else []) + [
                o["error"] for o in r["result"].get("receipts", []) if "error" in o
            ]
            if errors:
                rejections.append(dict(seq=r["seq"], tool=r["tool"], errors=errors))
        rows.append(
            dict(
                window=idx,
                native_events=len(native),
                first_request=w["first_request"],
                last_request=w["last_request"],
                calls=len(batch),
                reply=w["reply"],
                messages=messages,
                rejections=rejections,
                settlement=w["closure"],
                captain=h["post"]["hp"],
                gold=h["post"]["gold"],
                level=h["post"]["level"],
                reserve=h["reserve"],
            )
        )
    check(
        seq == len(actions) and next_request - 1 == len(list(trace.glob("api-*.json"))),
        "Trailing records",
    )
    if drift:
        faults.append(
            "Participant tool descriptions changed within the recorded edition"
        )
    return dict(
        catalogue_drift=list(drift.values()),
        reserve_delivery=reserve_delivery(league.history),
        score=score["total"],
        scores=score["scores"],
        usage=dict(totals),
        peak_input=peak,
        requests=requests,
        native_compactions=boundaries,
        adoptions=[{k: v for k, v in s.items() if k != "text"} for s in summaries],
        missing_usage=missing,
        provider_failures=failures,
        faults=faults,
        windows=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    d = p.parse_args().dest
    try:
        out = audit(d)
    except ValueError as exc:
        p.exit(2, f"Audit failed: {exc}\n")
    write(d / "audit.json", out)
    print(out["score"], out["usage"], out["faults"])
