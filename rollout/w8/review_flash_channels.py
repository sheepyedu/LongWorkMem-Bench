"""Re-run failed read-only channel calls on the same dated evidence with the repaired interface."""

import argparse, hashlib, json
from pathlib import Path
from tasks.w8.v21.office import dispatch


def review(run, deck):
    output = []
    unrelated = []
    for sh in range(1, 15):
        names = {}
        for line in (run / "trace" / f"turn-{sh}.jsonl").open():
            event = json.loads(line)
            for item in event.get("message", {}).get("content", []):
                if not isinstance(item, dict):
                    continue
                if item.get("type") == "tool_use":
                    names[item["id"]] = (item["name"], item["input"])
                if item.get("type") != "tool_result" or not item.get("is_error"):
                    continue
                name, args = names[item["tool_use_id"]]
                if name != "mcp__table__read_stream":
                    unrelated.append(
                        dict(shift=sh, tool=name, tool_use_id=item["tool_use_id"])
                    )
                    continue
                reply = dispatch(run, deck, sh, "read_stream", args, None)
                page = reply.get("page") or {}
                output.append(
                    dict(
                        shift=sh,
                        tool_use_id=item["tool_use_id"],
                        request=args,
                        original_error=item["content"],
                        readable=bool(page),
                        structured_reason=reply.get("reason"),
                        page_attendance=page.get("attendance"),
                        page_sha256=hashlib.sha256(page["text"].encode()).hexdigest()
                        if page
                        else None,
                    )
                )
    return dict(
        read_failures=output,
        restored_pages=sum(r["readable"] for r in output),
        other_native_errors=unrelated,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("deck", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    result = review(a.run, a.deck)
    a.dest.write_text(json.dumps(result, indent=2) + "\n")
    print(
        len(result["read_failures"]),
        result["restored_pages"],
        len(result["other_native_errors"]),
    )
