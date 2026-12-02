"""Independent metrics for public material, provider accounting and native compactions."""

import json
from pathlib import Path
from tasks.codex_trace import read_messages
from .run import packed
from .replay import replay


def accounting(root):
    m = json.loads((root / "manifest.json").read_text())
    if m.get("harness") == "claude-code":
        from .claude_audit import audit

        result = audit(root)
        return dict(
            observed=bool(result["usage"]),
            provider_tokens=result["usage"],
            missing_usage=result["missing_usage"],
            native_compactions=[e["window"] for e in result["native_compactions"]],
            summary_adoptions=result["adoptions"],
            provider_requests=len(result["requests"]),
        )
    all_values = []
    comp = []
    calls_at_compaction = []
    calls = []
    contexts = set()
    for w in m["windows"]:
        i = w["index"]
        for row in read_messages(root / f"trace/turn-{i}.jsonl"):
            e = row["message"]
            p = e.get("params", {})
            method = e.get("method")
            if p.get("threadId", m["thread"]) != m["thread"]:
                continue
            if method == "thread/tokenUsage/updated":
                v = p["tokenUsage"]
                contexts.add(v.get("modelContextWindow"))
                if not all_values or v["total"] != all_values[-1][1]["total"]:
                    all_values.append((i, v))
            if method == "item/completed" and p["item"]["type"] == "contextCompaction":
                comp.append(i)
                calls_at_compaction.append(len(calls))
            if method == "item/tool/call":
                calls.append({"window": i, "tool": p.get("tool")})
    if not all_values:
        return {"observed": False, "native_compactions": comp}
    total = all_values[-1][1]["total"]
    return dict(
        observed=True,
        attributable_tokens=total,
        inherited_native_counter=dict.fromkeys(total, 0),
        first_event=all_values[0][1],
        last_event=all_values[-1][1],
        reported_window_sizes=sorted(x for x in contexts if x),
        native_compactions=comp,
        compaction_order=[
            {
                "window": w,
                "previous_tool": calls[n - 1] if n else None,
                "next_tool": calls[n] if n < len(calls) else None,
            }
            for w, n in zip(comp, calls_at_compaction)
        ],
        post_compaction_tool_calls=[len(calls) - n for n in calls_at_compaction],
        native_tool_calls=len(calls),
        usage_updates_distinct=len(all_values),
        peak_last_input=max(v["last"]["inputTokens"] for i, v in all_values),
    )


def measure(root):
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    count = lambda s: len(enc.encode_ordinary(s))
    m = json.loads((root / "manifest.json").read_text())
    t, score = replay(root)
    acts = list(read_messages(root / "trace/actions.jsonl"))
    issued = set()
    read = set()
    documents = set()
    panels = set()
    receipts = set()
    testimony = set()
    sent = outputs = 0
    for w in m["windows"]:
        message = (root / f"trace/prompt-{w['index']}.txt").read_text()
        panel = json.loads(message.splitlines()[-1])
        panel.pop("previous_resolution", None)
        for doc in panel.pop("issue_bag", []):
            v = packed({"path": doc["path"], "record": doc})
            issued.add(v)
            documents.add(v)
        for k, rows in panel.pop("depositions", {}).items():
            testimony.add(packed([k, rows]))
        panels.add(packed(panel))
        sent += count(message)
        outputs += count(w["reply"])
    for a in acts:
        val = a["result"]
        sent += count(json.dumps(val, ensure_ascii=False))
        outputs += count(packed(a["args"]))
        for x in val.get("documents", []):
            v = packed(x)
            read.add(v)
            documents.add(v)
        if a["tool"] == "act" and "outcome" in val:
            receipts.add(packed(val))
    return dict(
        native=accounting(root),
        counter="o200k_base estimate; exact canonical records rather than semantic entropy",
        public_prompts_and_tool_results=sent,
        visible_replies_and_tool_arguments=outputs,
        distinct_case_packets_receipts_and_read_records=sum(
            count(v)
            for group in (panels, receipts, documents, testimony)
            for v in group
        ),
        issued_source_documents=len(issued),
        issued_source_document_tokens=sum(map(count, issued)),
        read_document_versions=len(read),
        deposition_trays=len(testimony),
        deposition_tray_tokens=sum(map(count, testimony)),
        host_score=score["total"],
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    print(json.dumps(measure(a.root), indent=2))
