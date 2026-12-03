"""Reconcile the Claude Code transcript, model requests and desk receipts."""

from collections import Counter, defaultdict
import json
from .blindness import HIDDEN
from .claude_run import CATALOG
from .trace_review import filed_batch, rows


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def review(path, manifest):
    trace = path / "trace"
    issued = defaultdict(list)
    for row in rows(trace / "tools.jsonl"):
        issued[row["window"]].append(row)
    reports, issues = [], []
    usage = Counter()
    for turn in manifest["turns"]:
        window = turn["window"]
        calls, replies, summaries = {}, {}, []
        boundaries = []
        events = list(rows(trace / f"turn-{window}.jsonl"))
        for event in events:
            if event.get("subtype") == "compact_boundary":
                boundaries.append(event.get("uuid"))
            if event["type"] == "result":
                summaries.append(event.get("result", ""))
                if event.get("is_error"):
                    issues.append(
                        dict(
                            window=window, issue="Claude reported an unsuccessful turn"
                        )
                    )
            for block in event.get("message", {}).get("content", []):
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    calls[block["id"]] = (
                        block["name"].removeprefix("mcp__table__"),
                        block["input"],
                    )
                if block.get("type") == "tool_result":
                    content = block["content"]
                    value = (
                        content[0]["text"]
                        if isinstance(content, list) and len(content) == 1
                        else content
                    )
                    if isinstance(value, str):
                        try:
                            value = json.loads(value)
                        except ValueError:
                            pass
                    replies[block["tool_use_id"]] = value
        if len(summaries) != 1 or not summaries[0].strip():
            issues.append(
                dict(window=window, issue="Missing or ambiguous Claude final report")
            )
        expected = issued[window]
        native = Counter(
            canonical([*call, replies.get(key)]) for key, call in calls.items()
        )
        trusted = Counter(
            canonical([r["tool"], r["args"], r["result"]]) for r in expected
        )
        if native != trusted or set(calls) != set(replies):
            issues.append(
                dict(
                    window=window,
                    issue="Claude native receipt difference",
                    missing=sum((trusted - native).values()),
                    extra=sum((native - trusted).values()),
                )
            )
        reports.append(
            dict(
                window=window,
                native_lines=len(events),
                tools=len(expected),
                public_messages=summaries,
                rejected_calls=[
                    r["result"]
                    for r in expected
                    if isinstance(r["result"], dict) and "error" in r["result"]
                ],
                read_documents=[
                    r["args"]["doc_id"]
                    for r in expected
                    if r["tool"] == "read_document"
                    and isinstance(r["result"], dict)
                    and "error" not in r["result"]
                ],
                submitted=filed_batch(expected),
                native_compaction_items=boundaries,
            )
        )
    metered = requests = 0
    for f in sorted(trace.glob("api-*.json")):
        requests += 1
        row = json.loads(f.read_text())
        request = row.get("request", {})
        if HIDDEN.search(canonical(request)) or any(
            t["function"]["name"] not in CATALOG for t in request.get("tools", [])
        ):
            issues.append(
                dict(request=f.name, issue="Unexpected input or tool catalogue")
            )
        response = row.get("response", {})
        if response and response.get("model") != manifest["model"]:
            issues.append(dict(request=f.name, issue="Model mismatch"))
        if response.get("usage"):
            metered += 1
            usage.update({k: v for k, v in response["usage"].items() if type(v) == int})
    return (
        reports,
        issues,
        dict(requests_recorded=requests, usage_reported=metered, usage=dict(usage)),
    )
