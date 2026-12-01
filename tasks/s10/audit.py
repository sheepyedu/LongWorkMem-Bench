"""Cross-check native events, player-visible bytes, receipts, claims and host outcomes."""

import argparse
import json
from pathlib import Path
from tasks.codex_trace import native_usage, recorded_turn, read_messages
from .scoring import reserve_delivery
from .replay import replay, check
from .run import digest, write
from .seat import recorded_brief, recorded_tools

PRIVATE = (
    "s10-apexdraft-score",
    "block_replay(",
    "D1.1",
    "D2.1",
    "D3.1",
    "D4.1",
    "D5.1",
)


def audit(dest):
    league, score = replay(dest)
    manifest = json.loads((dest / "manifest.json").read_text())
    trace = dest / "trace"
    threads = list(read_messages(trace / "threads.jsonl"))
    names = [
        t["name"]
        for t in recorded_tools(manifest)
        if manifest["notes"] or t["name"] != "notes"
    ]
    check(
        len(threads) == 1
        and threads[0]["thread"] == manifest["thread"]
        and threads[0]["environments"] == []
        and threads[0]["context"] == recorded_brief(manifest)
        and threads[0]["tools"] == names
        and threads[0]["model"] == "gpt-6.1-terra",
        "Unexpected seat",
    )
    actions = list(read_messages(trace / "actions.jsonl"))
    first = manifest.get("first_native_window", 1)
    cursor = manifest["windows"][first - 2]["last_seq"] if first > 1 else 0
    public = []
    turn_notes = []
    peak = 0
    compactions = []
    for window in manifest["windows"][first - 1 :]:
        idx = window["index"]
        prompt = (trace / f"prompt-{idx}.txt").read_text()
        answer = recorded_turn(
            dest,
            idx,
            manifest["thread"],
            prompt,
            names,
            allow_empty_resource_listing=True,
        )
        check(answer == window["reply"], "Final reply mismatch")
        public.append(prompt)
        calls = []
        failures = []
        for rec in read_messages(trace / f"turn-{idx}.jsonl"):
            msg = rec["message"]
            params = msg.get("params", {})
            if msg.get("method") == "thread/tokenUsage/updated":
                peak = max(peak, params["tokenUsage"]["last"]["inputTokens"])
            if msg.get("method") != "item/completed":
                continue
            item = params["item"]
            if item["type"] == "contextCompaction":
                compactions.append(idx)
            if item["type"] != "dynamicToolCall":
                continue
            out = item["contentItems"][0]["text"]
            public.append(out)
            value = json.loads(out)
            x = actions[cursor]
            cursor += 1
            check(
                item["success"]
                and x["window"] == idx
                and (x["tool"], x["args"]) == (item["tool"], item["arguments"])
                and digest(x["result"]) == digest(value),
                f"Tool round trip differs at {cursor}",
            )
            calls.append(dict(seq=cursor, tool=x["tool"], args=x["args"]))
            errors = [
                row["error"] for row in value.get("receipts", []) if "error" in row
            ]
            if value.get("error"):
                errors.append(value["error"])
            if errors:
                failures.append(dict(seq=cursor, errors=errors))
        turn_notes.append(
            dict(
                window=idx,
                answer=answer,
                calls=calls,
                rejections=failures,
                outcome=window["closure"],
                private_board=league.history[idx - 1]["player"]["units"],
            )
        )
    check(cursor == len(actions), "Unconsumed journal entries")
    for body in [
        recorded_brief(manifest),
        json.dumps(recorded_tools(manifest)),
        threads[0].get("developer_instructions", ""),
        *public,
    ]:
        check(
            not any(w in body for w in PRIVATE),
            "Private grading marker in participant input",
        )
    return dict(
        reserve_delivery=reserve_delivery(league.history),
        score=score["total"],
        scores=score["scores"],
        usage=native_usage(
            dest, {"turns": [dict(attempts=[i]) for i in range(first, 25)]}
        ),
        peak_input=peak,
        compaction_windows=compactions,
        windows=turn_notes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    d = parser.parse_args().dest
    out = audit(d)
    write(d / "audit.json", out)
    print(out["score"], out["usage"])
