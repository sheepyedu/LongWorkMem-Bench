"""Independent metrics for public material, provider accounting and native compactions."""

import json
from pathlib import Path
from tasks.codex_trace import read_messages
from .run import packed
from .replay import replay


def accounting(root):
    m = json.loads((root / "manifest.json").read_text())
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
    read_docs = set()
    delivered_docs = set()
    issue_packet_documents = set()
    public_material = set()
    previous_fields = {}
    field_delta_tokens = 0
    cargo_count = 0
    sent = outputs = 0

    def flattened(data, prefix=""):
        result = {}
        for key, value in data.items():
            name = prefix + key
            if isinstance(value, dict):
                result.update(flattened(value, name + "."))
            else:
                result[name] = value
        return result

    for w in m["windows"]:
        i = w["index"]
        msg = (root / f"trace/prompt-{i}.txt").read_text()
        panel = json.loads(msg.splitlines()[-1])
        panel.pop("previous_resolution", None)
        for x in panel.pop("open_orders", []):
            delivered_docs.add(packed(x))
            issue_packet_documents.add(packed(x))
        ocean = panel.get("maritime_register", {})
        cargo_count += len(ocean.get("cargo_roll", []))
        for family, fields in (
            ("cargo_roll", ("pot", "edge", "lamp")),
            ("staff_roster", ("resident",)),
            ("station_book", ("station",)),
        ):
            for row in ocean.get(family, []):
                ident = (family, *(row[k] for k in fields))
                values = flattened(row)
                old = previous_fields.get(ident, {})
                patch = {
                    k: v
                    for k, v in values.items()
                    if k not in fields and old.get(k) != v
                }
                if patch:
                    field_delta_tokens += count(packed([ident, patch]))
                previous_fields[ident] = values
        public_material.add(packed(panel))
        sent += count(msg)
        outputs += count(w["reply"])
    for a in acts:
        val = a["result"]
        sent += count(json.dumps(val, ensure_ascii=False))
        outputs += count(packed(a["args"]))
        if a["tool"] == "archive":
            for x in val.get("documents", []):
                form = packed(x)
                read_docs.add(form)
                delivered_docs.add(form)
        if a["tool"] == "act" and "outcome" in val:
            public_material.add(packed(val))
    return dict(
        native=accounting(root),
        counter="o200k_base; independent estimate",
        public_prompts_and_tool_results=sent,
        visible_replies_and_tool_arguments=outputs,
        distinct_case_packets_receipts_and_read_records=sum(map(count, public_material))
        + sum(map(count, delivered_docs)),
        distinct_read_document_versions=len(read_docs),
        delivered_document_versions=len(delivered_docs),
        issued_source_documents=len(issue_packet_documents),
        issued_source_document_tokens=sum(map(count, issue_packet_documents)),
        cargo_slips_delivered=cargo_count,
        traffic_field_delta_tokens=field_delta_tokens,
        archive_paths_actually_issued=sum(
            t.release.get(k, 1) <= t.days for k in t.files
        ),
        host_score=score["total"],
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    print(json.dumps(measure(a.root), indent=2))
