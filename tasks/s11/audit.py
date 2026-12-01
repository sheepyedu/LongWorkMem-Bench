"""Check each native event, action and reply against the independent offline replay."""

import argparse, json
from pathlib import Path
from tasks.codex_trace import recorded_turn, read_messages, native_usage
from tasks.s10.run import digest, write
from .replay import replay, require
from .run import MODEL, BRIEF
from .seat import TOOLS


def audit(path):
    t, g = replay(path)
    m = json.loads((path / "manifest.json").read_text())
    names = [x["name"] for x in TOOLS if x["name"] != "notes"]
    tr = path / "trace"
    identity = list(read_messages(tr / "threads.jsonl"))
    require(
        len(identity) == 1
        and identity[0]["model"] == m["model"] == MODEL
        and identity[0]["context"] == BRIEF
        and identity[0]["environments"] == []
        and identity[0]["tools"] == names
        and identity[0]["thread"] == m["thread"],
        "Seat identity",
    )
    actions = list(read_messages(tr / "actions.jsonl"))
    cursor = 0
    windows = []
    chars = 0
    markers = [
        "grayhaven-contested-score",
        "physical_return_row_tokens",
        "substantive_row_tokens",
        "queue_selection_loss",
        "assignment_loss",
        "qualified_wrong_",
        "public_full_score_certificates",
    ]

    def visible(text):
        require(
            not any(k in text for k in markers),
            "Private scoring marker visible in host material",
        )

    visible(BRIEF)
    native_turn_ids = []
    session_file = path / "native-session.jsonl"
    if session_file.exists():
        for item in read_messages(session_file):
            if item["type"] == "session_meta":
                sm = item["payload"]
                require(
                    sm["id"] == m["thread"]
                    and sm["base_instructions"]["text"] == BRIEF
                    and [tool["name"] for tool in sm["dynamic_tools"]] == names,
                    "Native seat history differs",
                )
                require(
                    sm.get("forked_from_id") is None,
                    "Native parent identity",
                )
            if item["type"] == "turn_context":
                info = item["payload"]
                require(
                    info["model"] == MODEL and info["effort"] == m["effort"],
                    "Native model identity",
                )
                if info["turn_id"] not in native_turn_ids:
                    native_turn_ids.append(info["turn_id"])
    completed_ids = []
    for i, w in enumerate(m["windows"], 1):
        msg = (tr / f"prompt-{i}.txt").read_text()
        visible(msg)
        chars += len(msg)
        answer = recorded_turn(
            path, i, m["thread"], msg, names, allow_empty_resource_listing=True
        )
        require(answer == w["reply"], f"Reply {i}")
        calls = []
        rejects = []
        compacts = []
        items = []
        for row in read_messages(tr / f"turn-{i}.jsonl"):
            e = row["message"]
            if e.get("method") == "turn/completed":
                completed_ids.append(e["params"]["turn"]["id"])
            if e.get("method") != "item/completed":
                continue
            obj = e["params"]["item"]
            kind = obj["type"]
            items.append(kind)
            if kind == "contextCompaction":
                compacts.append(obj["id"])
            if kind != "dynamicToolCall":
                continue
            a = actions[cursor]
            cursor += 1
            value = obj["contentItems"][0]["text"]
            visible(value)
            chars += len(value)
            require(
                obj["success"]
                and (a["tool"], a["args"], a["window"])
                == (obj["tool"], obj["arguments"], i)
                and digest(json.loads(value)) == digest(a["result"]),
                f"Call {cursor}",
            )
            calls.append({"seq": cursor, "name": a["tool"], "args": a["args"]})
            if "error" in a["result"]:
                rejects.append([cursor, a["result"]["error"]])
        require(cursor == w["last_seq"], f"Native call boundary {i}")
        event = t.history[i - 1] if i <= len(t.history) else None
        windows.append(
            dict(
                window=i,
                phase=w["phase"],
                loop=w["loop"],
                day=w["day"],
                reply=answer,
                calls=calls,
                implicit=not any(
                    c["name"] in ("act", "final_deduction")
                    and "error" not in actions[c["seq"] - 1]["result"]
                    for c in calls
                ),
                rejections=rejects,
                compactions=compacts,
                native_items=items,
                outcome=w["outcome"],
                states=event["states"] if event else t.submission,
            )
        )
    require(cursor == len(actions), "Extra journal rows")
    if session_file.exists():
        require(
            native_turn_ids == completed_ids,
            "Unexpected native turn chronology",
        )
    usage = native_usage(
        path, {"turns": [{"attempts": [i]} for i in range(1, len(windows) + 1)]}
    )
    from .exposure import accounting

    costs = accounting(path)
    if not usage["missing_usage_attempts"] and costs["observed"]:
        usage.update(costs["attributable_tokens"])
    usage["inherited_counter"] = costs.get("inherited_native_counter")
    usage["native_compaction_windows"] = costs.get("native_compactions", [])
    return dict(
        score=g,
        usage=usage,
        visible_chars_including_repeated_receipts=chars,
        windows=windows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    report = audit(args.dest)
    write(args.dest / "score.json", report["score"])
    write(args.dest / "audit.json", report)
    print(report["score"]["total"], report["usage"])
