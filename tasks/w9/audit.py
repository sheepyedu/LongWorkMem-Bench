"""Read every physical event, pair every native call and preserve auditable business receipts."""

from collections import Counter
import json
from .catalogue import CHAINS, doc
from .codex_helpers import allowed
from .flow import digest, save
from .grade import grade
from tasks.codex_trace import recorded_turn, read_messages, native_usage


def audit(run):
    meta = json.loads((run / "manifest.json").read_text())
    name = meta["thread"]
    accounting = native_usage(run, meta)
    ordered = []
    turns = []
    exposure = {}
    before = {}
    re_read = set()
    compactions = 0
    for t in range(1, 10):
        path = run / "trace" / f"turn-{t}.jsonl"
        prompt = (run / "trace" / f"prompt-{t}.txt").read_text()
        answer = recorded_turn(
            run, t, name, prompt, allowed(), allow_empty_resource_listing=True
        )
        pending = {}
        calls = []
        events = Counter()
        lines = 0
        for physical, row in enumerate(read_messages(path), 1):
            lines = physical
            message = row["message"]
            method = message.get("method", "reply")
            events[method] += 1
            params = message.get("params", {})
            if method == "item/tool/call":
                pending[message["id"]] = (physical, params["tool"], params["arguments"])
            elif (
                row["direction"] == "send"
                and message.get("id") in pending
                and "result" in message
            ):
                start, tool, args = pending.pop(message["id"])
                res = message["result"]
                output = "\n".join(
                    item.get("text", "") for item in res.get("contentItems", [])
                )
                entry = dict(
                    turn=t,
                    start_line=start,
                    result_line=physical,
                    tool=tool,
                    arguments=args,
                    success=res.get("success"),
                    result=output,
                )
                ordered.append(entry)
                calls.append(entry)
                if tool == "office_shell" and res.get("success"):
                    for key, parts in CHAINS.items():
                        for i, (_, _, _, fact) in enumerate(parts):
                            # Only count genuine semantic exposure, not merely a filename in a directory list.
                            needle = " ".join(fact.split()[:7]).lower()
                            if needle in output.lower():
                                source = doc(key, i)
                                exposure[source] = (t, physical)
                                if source in before:
                                    re_read.add(source)
            elif (
                method == "item/completed"
                and params.get("item", {}).get("type") == "contextCompaction"
            ):
                for source in exposure:
                    before.setdefault(source, (t, physical))
                compactions += 1
        if pending:
            raise ValueError("Native tool response missing.")
        turns.append(
            dict(
                turn=t,
                events=lines,
                methods=events,
                calls=len(calls),
                errors=sum(not x["success"] for x in calls),
                final=answer,
                trace_sha256=digest(path),
            )
        )
    frozen = grade(run)
    previous = json.loads((run / "grade.json").read_text())
    if frozen != previous:
        reviewed = run / "reviewed-grade.json"
        if not reviewed.is_file() or frozen != json.loads(reviewed.read_text()):
            raise RuntimeError(
                "Deterministic regrade differs from the recorded score editions."
            )
    retained = set()
    for row in ordered:
        for source, (t, line) in before.items():
            if (
                (row["turn"], row["start_line"]) > (t, line)
                and source in str(row["arguments"])
                and row["tool"] != "office_shell"
            ):
                retained.add(source)
    final_audit = run / "snapshots/09/out"
    from .grade import read_submission

    submitted, _ = read_submission(final_audit)
    for case in (
        submitted.get("cases", []) if isinstance(submitted.get("cases"), list) else []
    ):
        if isinstance(case, dict) and isinstance(case.get("evidence_docs"), list):
            retained.update(
                s for s in case["evidence_docs"] if isinstance(s, str) and s in before
            )
    trace_diagnostics = dict(
        events=compactions,
        exposed_before=len(before),
        cited_later=len(retained),
        reread=len(retained & re_read),
    )
    # A zero denominator stays unobserved.
    trace_diagnostics["rate"] = len(retained) / len(before) if before else None
    with (run / "audit-calls.jsonl").open("w") as f:
        for row in ordered:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    result = dict(
        turns=turns,
        physical_events=sum(x["events"] for x in turns),
        calls=len(ordered),
        usage=accounting,
        compaction=trace_diagnostics,
        format_findings=frozen["format_findings"],
        unsupported_receipts=frozen["unsupported_receipts"],
    )
    save(run / "audit.json", result)
    return result
