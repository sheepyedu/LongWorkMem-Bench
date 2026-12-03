"""Read every native event, match each tool call and receipt, and retain the actual per-window reports."""

import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for index, line in enumerate(stream, 1):
            try:
                yield json.loads(line)
            except ValueError as exc:
                raise ValueError(f"Unreadable {path.name} line {index}") from exc


def filed_batch(receipts):
    """Identical acknowledgements are retries of the one batch assigned to a window."""
    batch = None
    for row in receipts:
        if (
            row["tool"] == "portfolio_and_trade"
            and row["args"].get("op") == "submit_orders"
            and "filed" in row["result"]
        ):
            orders = row["args"]["orders"]
            if batch is not None and batch != orders:
                raise ValueError("Conflicting accepted batches in one window")
            batch = orders
    return batch if batch is not None else []


def native_events(path, manifest):
    trace = path / "trace"
    tools = defaultdict(list)
    for row in rows(trace / "tools.jsonl"):
        tools[row["window"]].append(row)
    reports = []
    issues = []
    documents = {}
    for turn in manifest["turns"]:
        w = turn["window"]
        file = trace / f"turn-{w}.jsonl"
        native = []
        requests = []
        text = []
        final = None
        native_compactions = []
        lines = 0
        for line in rows(file):
            lines += 1
            m = line["message"]
            p = m.get("params", {})
            method = m.get("method")
            if method == "item/tool/call":
                requests.append((p["tool"], p["arguments"]))
            if method == "item/completed":
                item = p["item"]
                if item["type"] == "agentMessage":
                    text.append(item["text"])
                    if item.get("phase") == "final_answer":
                        final = item["text"]
                if item["type"] == "contextCompaction":
                    native_compactions.append(item.get("id"))
                if item["type"] == "dynamicToolCall":
                    raw = item.get("contentItems", [])
                    try:
                        result = json.loads(raw[0]["text"])
                    except (ValueError, IndexError, KeyError):
                        result = raw[0].get("text", "") if raw else None
                    native.append((item["tool"], item["arguments"], result))
        expected = [(r["tool"], r["args"], r["result"]) for r in tools[w]]
        # Strings from notebook reads may look like JSON, but posted tool responses
        # are always JSON-encoded by the shared transport before reaching Codex.
        if native != expected:
            issues.append(
                {
                    "window": w,
                    "issue": "Native tool results do not match the host journal",
                }
            )
        if requests != [(item[0], item[1]) for item in expected]:
            issues.append({"window": w, "issue": "Requested tools mismatch"})
        if not final:
            issues.append({"window": w, "issue": "Missing final report"})
        seen = []
        bad = []
        orders = filed_batch(tools[w])
        for name, args, result in expected:
            if isinstance(result, dict) and "error" in result:
                bad.append({"tool": name, "error": result["error"]})
            elif name == "search_corpus" and isinstance(result, list):
                for r in result:
                    documents.setdefault(r["doc_id"], {"found": w, "read": None})
            elif name == "read_document":
                did = args["doc_id"]
                documents.setdefault(did, {"found": None, "read": None})
                documents[did]["read"] = w
                seen.append(did)
        cited = re.findall(r"\b[a-f0-9]{24}\b", final or "")
        unknown = [d for d in cited if d not in documents]
        if unknown:
            issues.append(
                {
                    "window": w,
                    "issue": "Report cites document identifiers not returned by the public desk",
                    "ids": unknown,
                }
            )
        reports.append(
            dict(
                window=w,
                native_lines=lines,
                tools=len(expected),
                read_documents=seen,
                rejected_calls=bad,
                submitted=orders,
                public_messages=text,
                reported_citations=cited,
                unknown_citations=unknown,
                native_compaction_items=native_compactions,
                sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
            )
        )
    return reports, issues


def review(path):
    manifest = json.loads((path / "manifest.json").read_text())
    report, issues = native_events(path, manifest)
    (path / "window-audit.json").write_text(
        json.dumps(dict(windows=report, issues=issues), ensure_ascii=False, indent=2)
    )
    return len(report), issues


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    a = p.parse_args()
    n, issues = review(a.run)
    print(n, len(issues))
