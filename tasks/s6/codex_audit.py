"""Bind native Codex tool dispatches to the ordered host journal for every window."""

import json

from tasks.codex_trace import native_usage, recorded_turn

from .codex import SEAT_INSTRUCTIONS
from .desk import Desk
from .input_contract import guidance, rules
from .run import window_prompt
from .tools import FESTIVAL_TOOLS


def verify_native(path, meta):
    trace = path / "trace"
    (thread,) = [
        json.loads(line) for line in (trace / "threads.jsonl").read_text().splitlines()
    ]
    version = meta["input_version"]
    replica = Desk(meta["seed"], input_version=version)
    allowed = [tool["name"] for tool in FESTIVAL_TOOLS]
    if (
        meta["status"] != "complete"
        or thread["thread"] != meta["session"]
        or thread["model"] != meta["model"]
        or thread["effort"] != meta["effort"]
        or thread["developer_instructions"] != SEAT_INSTRUCTIONS
        or thread["tools"] != allowed
        or thread["environments"] != []
        or thread["context"] != rules(version) + guidance(version)
    ):
        raise ValueError("Codex thread configuration mismatch")
    if [t["window"] for t in meta["turns"]] != list(range(1, replica.game.length + 1)):
        raise ValueError("Missing or reordered windows")
    attempts = [idx for t in meta["turns"] for idx in t["attempts"]]
    if attempts != list(range(1, len(attempts) + 1)) or set(
        trace.glob("turn-*.jsonl")
    ) != {trace / f"turn-{i}.jsonl" for i in attempts}:
        raise ValueError("Unexpected native turn inventory")
    summaries, compactions, peak = [], [], 0
    pending = {}
    with (trace / "table.jsonl").open() as journal:
        records = (json.loads(line) for line in journal)
        for entry in meta["turns"]:
            stage = entry["window"]
            if stage > 1:
                replica.next_round()
                if next(records)[:3] != [stage, "director", {}]:
                    raise ValueError("Missing director transition")
            for idx in entry["attempts"]:
                prompt = window_prompt(replica)
                if (trace / f"prompt-{idx}.txt").read_text() != prompt:
                    raise ValueError("Window prompt mismatch")
                summaries.append(
                    recorded_turn(path, idx, meta["session"], prompt, allowed)
                )
                for line in (trace / f"turn-{idx}.jsonl").read_text().splitlines():
                    msg = json.loads(line)["message"]
                    method, params = msg.get("method"), msg.get("params", {})
                    if method == "item/tool/call":
                        name, args = params["tool"], params["arguments"]
                        row = next(records)
                        if row[:3] != [stage, name, args]:
                            raise ValueError(f"Unexpected dispatch at window {stage}")
                        replica.dispatch(name, args)
                        # Completion order can differ for parallel calls. recorded_turn
                        # binds the response ID and completion to this original call.
                        pending[msg["id"]] = row[3]
                    elif (
                        "result" in msg
                        and msg.get("id") in pending
                        and "contentItems" in msg["result"]
                    ):
                        expected = pending.pop(msg["id"])
                        if (
                            not msg["result"]["success"]
                            or json.loads(msg["result"]["contentItems"][0]["text"])
                            != expected
                        ):
                            raise ValueError(f"Tool receipt mismatch at window {stage}")
                    elif method == "thread/tokenUsage/updated":
                        if params["threadId"] != meta["session"]:
                            raise ValueError("Token usage from wrong thread")
                        peak = max(peak, params["tokenUsage"]["last"]["inputTokens"])
                    elif (
                        method == "item/completed"
                        and params["item"]["type"] == "contextCompaction"
                    ):
                        compactions.append(idx)
            if pending or not replica.game.closed or replica.reflection_due:
                raise ValueError(f"Incomplete Codex window {stage}")
        if next(records, None) is not None:
            raise ValueError("Unexpected trailing tool journal")
    usage = native_usage(path, meta)
    if usage != json.loads((path / "usage.json").read_text()):
        raise ValueError("Native usage mismatch")
    return dict(
        usage=usage,
        peak_input=peak,
        tool_calls=usage["tool_calls"],
        compaction_events=compactions,
        summaries=summaries,
    )
