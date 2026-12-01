"""Independent metrics for public material, provider accounting and native compactions."""

import json
from pathlib import Path
from tasks.codex_trace import read_messages
from .run import packed
from .replay import replay


def accounting(root):
    m = json.loads((root / "manifest.json").read_text())
    first = m["first_native_window"]
    all_values = []
    comp = []
    calls_at_compaction = []
    calls = []
    contexts = set()
    for w in m["windows"][first - 1 :]:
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
                calls.append(i)
    if not all_values:
        return {"observed": False, "native_compactions": comp}
    # A first event on a native fork can carry the parent's total as a snapshot.
    # Subtract its exact inherited total; do not count the shared prefix twice.
    inherited = {k: 0 for k in all_values[0][1]["total"]}
    sum_last = {k: 0 for k in inherited}
    for _, v in all_values:
        for k in sum_last:
            sum_last[k] += v["last"].get(k, 0)
    if first > 1:
        baseline = m["windows"][first - 2]["usage"]
        initial = all_values[0][1]
        for k in inherited:
            diff = initial["total"][k] - initial["last"][k]
            prior = baseline.get(k, 0)
            inherited[k] = (
                prior if initial["total"][k] == prior or diff == prior else diff
            )
    total = {k: v - inherited[k] for k, v in all_values[-1][1]["total"].items()}
    return dict(
        observed=True,
        attributable_tokens=total,
        inherited_native_counter=inherited,
        first_event=all_values[0][1],
        last_event=all_values[-1][1],
        reported_window_sizes=sorted(x for x in contexts if x),
        native_compactions=comp,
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
    read_docs = {}
    public_material = {}
    sent = outputs = 0
    prefix = m["first_native_window"] - 1
    for w in m["windows"]:
        i = w["index"]
        msg = (root / f"trace/prompt-{i}.txt").read_text()
        panel = json.loads(msg.splitlines()[-1])
        panel.pop("previous_resolution", None)
        panel.pop("last_resolution", None)
        public_material[packed(panel)] = 1
        if i > prefix:
            sent += count(msg)
            outputs += count(w["reply"])
    for a in acts:
        val = a["result"]
        if a["window"] > prefix:
            sent += count(json.dumps(val, ensure_ascii=False))
            outputs += count(packed(a["args"]))
        if a["tool"] == "archive" and "record" in val:
            read_docs[packed([val["path"], val["record"]])] = 1
        if a["tool"] == "act" and "outcome" in val:
            public_material[packed(val)] = 1
    return dict(
        native=accounting(root),
        counter="o200k_base; independent estimate",
        public_prompts_and_tool_results=sent,
        visible_replies_and_tool_arguments=outputs,
        distinct_case_packets_receipts_and_read_records=sum(map(count, public_material))
        + sum(map(count, read_docs)),
        distinct_read_document_versions=len(read_docs),
        archive_paths_actually_issued=len(t.files),
        host_score=score["total"],
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    print(json.dumps(measure(a.root), indent=2))
