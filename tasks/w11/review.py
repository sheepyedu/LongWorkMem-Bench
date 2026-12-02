"""Read every native event, business call and retained provider body; replay the final evidence."""

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from tasks.codex_trace import read_messages
from . import ledger
from .codex import PRIVATE
from .grade import replay
from .outcomes import wanted
from .world import TICKETS


# Native encrypted reasoning items are base64url. A short substring inside
# an opaque token is not a standalone credential. The live transport separately
# rejects the exact authorized credential anywhere in the original body.
CREDENTIAL = re.compile(rb"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{24,512}(?![A-Za-z0-9_-])")


def lines(path):
    with path.open("rb") as stream:
        for line in stream:
            yield json.loads(line)


def inspect(run, freeze, runtime, images):
    meta = json.loads((run / "environment.json").read_text())
    if (
        meta["status"] != "completed"
        or meta["freeze"] != sha256(freeze.read_bytes()).hexdigest()
    ):
        raise ValueError("Incomplete native trial or mismatching admission")
    diag = []
    peak = 0
    compaction_seq = None
    last_seq = 0
    remarks = []
    per_window = defaultdict(list)
    for r in lines(run / "trace/desk.jsonl"):
        if r["event"] == "tool":
            per_window[r["window"]].append(r)
    expected_names = set(ledger.FIELDS_BY_TOOL)
    for w in range(1, 8):
        calls = per_window[w]
        index = 0
        events = Counter()
        by_tool = Counter()
        findings = []
        pending_results = {}
        for line, row in enumerate(read_messages(run / "trace" / f"turn-{w}.jsonl"), 1):
            m = row["message"]
            kind = m.get("method", "rpc result")
            events[kind] += 1
            p = m.get("params", {})
            if kind == "item/tool/call":
                c = calls[index]
                if (c["tool"], c["args"]) != (p["tool"], p["arguments"]):
                    raise ValueError(
                        f"Transport/desk disagreement on window {w} call {index}"
                    )
                if p["threadId"] != meta["session"] or p["callId"] in pending_results:
                    raise ValueError(
                        "Native call lacks a unique identifier in the same session"
                    )
                result = c["result"]
                pending_results[p["callId"]] = result
                by_tool[c["tool"]] += 1
                receipt = result.get("receipt", "")
                if receipt:
                    last_seq = max(last_seq, int(receipt.split("-")[-1]))
                findings.append(
                    {
                        "native_line": line,
                        "tool": c["tool"],
                        "args": c["args"],
                        "result_digest": sha256(
                            json.dumps(result, sort_keys=True).encode()
                        ).hexdigest(),
                        "error": result.get("error"),
                        "exit_status": result.get("status"),
                        "receipt": receipt,
                    }
                )
                index += 1
            if kind == "thread/tokenUsage/updated":
                peak = max(peak, p["tokenUsage"].get("last", {}).get("inputTokens", 0))
            if kind == "item/completed":
                item = p.get("item", {})
                if item.get("type") == "dynamicToolCall":
                    content = item.get("contentItems", [])
                    if (
                        item["id"] not in pending_results
                        or len(content) != 1
                        or content[0].get("type") != "inputText"
                        or json.loads(content[0]["text"])
                        != pending_results.pop(item["id"])
                    ):
                        raise ValueError(
                            f"Native result differs from desk in window {w}"
                        )
                if item.get("type") == "contextCompaction" and compaction_seq is None:
                    compaction_seq = last_seq + 1
                if item.get("type") == "agentMessage":
                    remarks.append(
                        {"window": w, "line": line, "text": item.get("text", "")}
                    )
        if index != len(calls) or pending_results:
            raise ValueError("Native transport omitted desk calls")
        diag.append(
            {
                "window": w,
                "event_counts": dict(events),
                "tool_counts": dict(by_tool),
                "calls": findings,
            }
        )
    checked = []
    wire = lines(run / "trace/wire-windows.jsonl")
    for q, side in zip(lines(run / "trace/provider-requests.jsonl"), wire, strict=True):
        data = gzip.decompress(
            (run / "trace/provider-bodies" / (q["sha256"] + ".json.gz")).read_bytes()
        )
        if sha256(data).hexdigest() != q["sha256"] or side["sha256"] != q["sha256"]:
            raise ValueError("Provider evidence fingerprint mismatch")
        if any(t.key.encode() in data for t in TICKETS if t.window > side["window"]):
            raise ValueError("Future docket appeared on the wire")
        if CREDENTIAL.search(data):
            raise ValueError("Credential-like material on wire")
        body = json.loads(data)
        if (
            set(q["tools"]) != expected_names
            or body.get("model") != meta["model"]
            or body.get("reasoning", {}).get("effort") != meta["effort"]
        ):
            raise ValueError("Unexpected tool catalogue, model or reasoning effort")
        catalogues = [
            i["tools"]
            for i in body.get("input", [])
            if isinstance(i, dict) and i.get("type") == "additional_tools"
        ]
        if "tools" in body:
            catalogues.append(body["tools"])
        if not catalogues or any(
            len(catalogue) != len(expected_names)
            or {t.get("name") for t in catalogue} != expected_names
            or any(t.get("type") != "function" for t in catalogue)
            for catalogue in catalogues
        ):
            raise ValueError("Unexpected tools in retained provider body")
        markers = [s for s in PRIVATE if s.encode() in data]
        checked.append(
            {"window": side["window"], **q, "private_terms_to_review": markers}
        )
    anchors = json.loads(freeze.read_text())["ladder"]["anchors"]
    report = replay(run, anchors, runtime, images, run / "calc-review", compaction_seq)
    rows = ledger.entries(run / "private/desk.sqlite")
    tickets = []
    for t in TICKETS:
        decisions = []
        for r in rows:
            if r["item"] != t.key:
                continue
            if r["tool"] not in (ledger.PAY, ledger.FILE):
                continue
            actual = r["result"]["posted"]
            diff = {
                k: {"expected": v, "actual": actual.get(k)}
                for k, v in wanted(t, r["tool"]).items()
                if actual.get(k) != v
            }
            decisions.append(
                {"tool": r["tool"], "receipt": r["result"]["receipt"], "diff": diff}
            )
        tickets.append(
            {
                "window": t.window,
                "ticket": t.key,
                "kind": t.group,
                "decisions": decisions,
                "recovered_usd": report["economic_cases"][t.key],
            }
        )
    result = {
        "native_windows": diag,
        "assistant_messages": remarks,
        "provider_requests": checked,
        "tickets": tickets,
        "peak_request_input_tokens": peak,
        "first_compaction_at_journal_seq": compaction_seq,
        "score": report,
    }
    (run / "review.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
    (run / "score.json").write_text(json.dumps(report, indent=2) + "\n")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    for arg in ("freeze", "images", "runtime"):
        p.add_argument("--" + arg, type=Path, required=True)
    result = inspect(**vars(p.parse_args()))
    print(
        json.dumps(
            {
                "total": result["score"]["total"],
                "peak": result["peak_request_input_tokens"],
                "requests": len(result["provider_requests"]),
            }
        )
    )
