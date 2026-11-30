"""Enumerate every Claude event and correlate actual upstream attempts with frozen receipts."""

import argparse
import json
from pathlib import Path

from tasks.w1.review import events, summarize, verify_office

from tasks.codex_trace import recorded_turn

from .desk import DAYS, MAILBOX, form, prompt
from .grade import grade
from .records import sent
from .run import verify


PRIVATE = (
    "w6-close-score/",
    "tasks.w6.grade",
    "tasks/w6/grade.py",
    "tasks.w6.reference",
    "tasks/w6/reference.py",
    "tasks.w6.controls",
    "tasks/w6/controls.py",
)


def trace_summary(run):
    meta = verify(run)
    host_grade = json.loads((run / "grade.json").read_text())
    if host_grade != grade(run):
        raise ValueError("Host grade differs from frozen replay")
    trace = run / "trace"
    hits = {}

    def scan(path, body):
        found = [marker for marker in PRIVATE if marker in body]
        if found:
            hits[path.name] = found

    if meta["mode"] == "Codex app-server":
        (thread,) = [
            json.loads(line)
            for line in (trace / "threads.jsonl").read_text().splitlines()
        ]
        allowed = ["office_shell", "office_draft", "office_deliver"]
        if thread["thread"] != meta["session"] or thread["tools"] != allowed:
            raise ValueError("Unexpected Codex office")
        scan(trace / "threads.jsonl", json.dumps(thread))
        for day in DAYS:
            recorded_turn(run, day, meta["session"], prompt(day), allowed)
    elif meta["mode"] == "Claude Code":
        usage = summarize(run)
        if any(
            usage[k]
            for k in (
                "missing_request_files",
                "request_record_issues",
                "turn_record_issues",
            )
        ):
            raise ValueError("Incomplete Claude evidence")
        for path in trace.glob("api-*.json"):
            scan(path, json.dumps(json.loads(path.read_text())["request"]))
        for day in DAYS:
            verify_office(trace / f"turn-{day}.jsonl")
    else:
        raise ValueError("Expected a formal Codex or Claude run")
    for day in DAYS:
        path = trace / f"turn-{day}.jsonl"
        scan(path, path.read_text())
    return dict(
        mode=meta["mode"],
        windows=len(meta["turns"]),
        host_score=host_grade["score"],
        version=host_grade["version"],
        private_marker_hits=hits,
    )


def inspect(run):
    summary = trace_summary(run)
    if summary["mode"] == "Codex app-server":
        print(json.dumps(summary, indent=2))
        return
    usage = summarize(run)
    for path in sorted((run / "trace").glob("api-*.json")):
        record = json.loads(path.read_text())
        choice = (record.get("response", {}).get("choices") or [{}])[0]
        message = choice.get("message", {})
        print(
            json.dumps(
                {
                    "upstream_status": record.get("upstream_status"),
                    "gateway_status": record.get("status"),
                    "finish": choice.get("finish_reason"),
                    "plain_tool_markup": (
                        "DSML" in str(message.get("content", ""))
                        and not message.get("tool_calls")
                    ),
                    "request_file": path.name,
                    "bytes": path.stat().st_size,
                    "private_strings_present": [
                        s for s in PRIVATE if s in json.dumps(record.get("request", {}))
                    ],
                }
            )
        )
    for day in DAYS:
        path = run / "trace" / f"turn-{day}.jsonl"
        verify_office(path)
        for n, event in events(path):
            if event is None:
                raise ValueError(f"Damaged event: {path.name}:{n}")
            # Preserve every action, result, assistant claim and technical event for human review.
            print(json.dumps([day, n, event], ensure_ascii=False))
        name, _ = form(day)
        print(
            json.dumps(
                {
                    "day": day,
                    "expected_mailbox": MAILBOX.get(day),
                    "frozen": (run / "snapshots" / str(day) / name).is_file(),
                    "deliveries": [event for event, _ in sent(run, day)],
                }
            )
        )
    print(json.dumps(usage, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--summary", action="store_true")
    args = p.parse_args()
    if args.summary:
        print(json.dumps(trace_summary(args.run), indent=2))
    else:
        inspect(args.run)
