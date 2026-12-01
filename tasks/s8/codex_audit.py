"""Audit S8's recorded Codex tool exchanges against the Docker replay journal."""

import argparse
import json
from pathlib import Path

from tasks.codex_trace import empty_resource_listing, native_usage, recorded_turn
from tasks.s4.records import read_lines

from .audit import MARKERS
from .interface import TOOLS
from .orders import FIELD_MANUAL, PROTOCOL, TOTAL
from .relief import shift_starts


def audit(run):
    trace = run / "trace"
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["protocol"] != PROTOCOL:
        raise ValueError("Unexpected S8 voyage")
    threads = list(read_lines(trace / "threads.jsonl"))
    starts = shift_starts(manifest)
    allowed = [t["name"] for t in TOOLS]
    if (
        manifest["harness"] != "codex-app-server"
        or manifest["status"] != "complete"
        or len(threads) != len(starts)
        or len({th["thread"] for th in threads}) != len(starts)
    ):
        raise ValueError("Unexpected Codex harness or crew count")

    def check_input(text):
        if any(marker in text for marker in MARKERS):
            raise ValueError("Private evaluator marker in a player-visible input")

    for th in threads:
        if (
            th["model"] != manifest["model"]
            or th["effort"] != manifest["effort"]
            or th["context"] != FIELD_MANUAL
            or th["tools"] != allowed
            or th["environments"] != []
        ):
            raise ValueError(
                "Unexpected Codex model, tools, instructions or environment"
            )
        check_input(th["context"])
        check_input(th.get("developer_instructions", ""))
    check_input(json.dumps(TOOLS))
    journal = list(read_lines(trace / "mcp.jsonl"))
    turns = []
    peak = 0
    windows = set()
    errors = []
    compactions = []
    empty_listings = []
    turn_ids = set()
    blocks = manifest["blocks"]
    if [b["phase"] for b in blocks] != [str(i) for i in range(1, TOTAL + 1)]:
        raise ValueError("Invalid watch schedule")
    if {p.name for p in trace.glob("turn-*.jsonl")} != {
        f"turn-{b['index']}.jsonl" for b in blocks
    }:
        raise ValueError("Missing or unaccounted Codex turns")
    for block in blocks:
        i = block["index"]
        thread = threads[sum(i >= t for t in starts) - 1]
        if (
            block["first_session"] != (i in starts)
            or block["session"] != thread["thread"]
        ):
            raise ValueError("Unexpected Codex thread change")
        prompt = (trace / f"prompt-{i}.txt").read_text()
        check_input(prompt)
        answer = recorded_turn(
            run, i, thread["thread"], prompt, allowed, allow_empty_resource_listing=True
        )
        native = []
        updates = 0
        for row in read_lines(trace / f"turn-{i}.jsonl"):
            msg = row["message"]
            method = msg.get("method")
            p = msg.get("params", {})
            if method == "turn/completed":
                tid = p["turn"]["id"]
                if tid in turn_ids:
                    raise ValueError("Repeated turn ID")
                turn_ids.add(tid)
            if method == "thread/tokenUsage/updated":
                if p["threadId"] != thread["thread"]:
                    raise ValueError("Usage attributed to a different session")
                use = p["tokenUsage"]
                peak = max(peak, use["last"]["inputTokens"])
                windows.add(use["modelContextWindow"])
                updates += 1
            if method != "item/completed":
                continue
            item = p["item"]
            if empty_resource_listing(item):
                empty_listings.append({"turn": i, "tool": item["tool"]})
            if item["type"] == "contextCompaction":
                compactions.append(i)
            if item["type"] == "dynamicToolCall":
                if not item["success"]:
                    raise ValueError(f"Codex tool transport failure at turn {i}")
                check_input(item["contentItems"][0]["text"])
                value = json.loads(item["contentItems"][0]["text"])
                if "error" in value:
                    errors.append(
                        {"turn": i, "tool": item["tool"], "message": value["error"]}
                    )
                native.append((item["tool"], item["arguments"], value))
        desk = journal[block["first_tool"] - 1 : block["last_tool"]]
        if native != [(r["tool"], r["args"], r["result"]) for r in desk]:
            raise ValueError(f"Native / desk journal mismatch at {i}")
        turns.append(
            {
                "turn": i,
                "phase": block["phase"],
                "tools": len(native),
                "usage_updates": updates,
                "answer": answer,
            }
        )
    usage = native_usage(run, {"turns": [{"attempts": [b["index"]]} for b in blocks]})
    return {
        "model": thread["model"],
        "effort": thread["effort"],
        "sessions": len(threads),
        "crew_starts": list(starts),
        "visible_private_marker_hits": 0,
        "rounds": len(turns),
        "usage": usage,
        "peak_reported_input": peak,
        "reported_context_windows": sorted(windows),
        "compaction_rounds": compactions,
        "empty_resource_listings": empty_listings,
        "tool_errors": errors,
        "turns": turns,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
