"""Enumerate every Claude event and correlate actual upstream attempts with frozen receipts."""

import argparse
import json
from pathlib import Path

from tasks.w1.review import events, summarize, verify_office

from .desk import DAYS, MAILBOX, form
from .records import sent
from .run import verify


def inspect(run):
    verify(run)
    usage = summarize(run)
    private = (
        "w6-close-score/",
        "tasks.w6.grade",
        "tasks/w6/grade.py",
        "tasks/w6/reference.py",
    )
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
                        s for s in private if s in json.dumps(record.get("request", {}))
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
    inspect(p.parse_args().run)
