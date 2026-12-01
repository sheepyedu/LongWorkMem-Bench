"""Recover contemporaneously transmitted non-cash reconciliations in the frozen 3.0 interface."""

import json
from ...codex_trace import read_messages
from .trade import ENTRY


def rejected_historical(run):
    result = {}
    captured = run / "observed-batches"
    if not captured.is_dir():
        return result
    for t in range(1, 10):
        native = run / "trace" / f"turn-{t}.jsonl"
        if not native.exists():
            continue
        pending = {}
        for line, row in enumerate(read_messages(native), 1):
            msg = row["message"]
            params = msg.get("params", {})
            if (
                msg.get("method") == "item/tool/call"
                and params["tool"] == "office_customs_file"
            ):
                pending[msg["id"]] = line
            elif (
                row["direction"] == "send"
                and msg.get("id") in pending
                and "result" in msg
            ):
                idx = pending.pop(msg["id"])
                batch = captured / f"turn-{t}-event-{idx}.json"
                if not batch.is_file() or not msg["result"].get("success"):
                    continue
                try:
                    filed = json.loads(batch.read_text())
                    replies = json.loads(msg["result"]["contentItems"][0]["text"])
                except (ValueError, IndexError, KeyError):
                    continue
                if (
                    not isinstance(filed, list)
                    or not isinstance(replies, list)
                    or len(filed) != len(replies)
                ):
                    continue
                for original, response in zip(filed, replies):
                    if not isinstance(original, dict) or not isinstance(response, dict):
                        continue
                    en = original.get("entry")
                    if not isinstance(en, str):
                        continue
                    e = ENTRY.get(en)
                    if not e or e.index >= 2 or original.get("operation") != "confirm":
                        continue
                    if (
                        response.get("error")
                        != "Use confirm for predecessor deposits and clear at the current arrival desk."
                    ):
                        continue
                    amounts = original.get("lots")
                    if (
                        not isinstance(amounts, dict)
                        or set(amounts) != {l.parcel for l in e.lots}
                        or any(type(v) != int for v in amounts.values())
                    ):
                        continue
                    result.setdefault(
                        e.entry,
                        dict(kind="verified_reconciliation", turn=t, lots=amounts),
                    )
    return result
