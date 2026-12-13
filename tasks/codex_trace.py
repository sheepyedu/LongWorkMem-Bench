"""Verify and count native Codex events without task-specific dependencies."""

import json


def empty_resource_listing(item):
    """Recognize Codex's built-in empty catalog response, never a read of a resource."""
    key = {"list_mcp_resources": "resources", "list_mcp_resource_templates": "resourceTemplates"}.get(item.get("tool"))
    if (not key or item.get("type") != "mcpToolCall" or item.get("server") != "codex"
        or item.get("status") != "completed" or item.get("arguments") != {}
        or any(item.get(k) is not None for k in ("environmentId", "appContext", "mcpAppUi", "pluginId", "error"))):
        return False
    result = item.get("result")
    if not isinstance(result, dict) or set(result) - {"content", "_meta", "structuredContent"}:
        return False
    if result.get("_meta") is not None or result.get("structuredContent") is not None:
        return False
    blocks = result.get("content")
    if not isinstance(blocks, list) or len(blocks) != 1 or not isinstance(blocks[0], dict):
        return False
    block = blocks[0]
    if set(block) != {"type", "text"} or block["type"] != "text" or not isinstance(block["text"], str):
        return False
    try:
        return json.loads(block["text"]) == {key: []}
    except ValueError:
        return False


def read_messages(path):
    # JSONL is delimited by physical newlines. U+0085 and U+2028 are valid
    # characters in a JSON string and often occur in shell tool results.
    with path.open("rb") as stream:
        for line in stream:
            yield json.loads(line)


def recorded_turn(run, idx, thread, prompt, allowed, *, allow_empty_resource_listing=False, interrupted=False, creation_mcp=False, failed=False):
    """Match native turn IDs, input, tool round trips and final answer.

    failed is opt-in: require a native failed terminal (or rejected start RPC),
    checking every observed action while allowing an unfinished final response.
    """
    path = run / "trace" / f"turn-{idx}.jsonl"
    calls, dispatches = {}, {}
    final = None
    start_id = turn_id = None
    completed = False
    cancellable = set()
    native_cancellations = set()
    interrupted_terminal = False
    failed_terminal = False
    for row in read_messages(path):
        direction, msg = row["direction"], row["message"]
        params = msg.get("params", {})
        method = msg.get("method")
        if failed and direction == "recv" and method is None and msg.get("id") == start_id and "error" in msg:
            failed_terminal = True
        if method == "turn/start":
            if (
                start_id is not None
                or direction != "send"
                or params["threadId"] != thread
            ):
                raise ValueError("Codex turn start differs")
            if (
                params["input"] != [{"type": "text", "text": prompt}]
                or params["environments"] != []
            ):
                raise ValueError("Codex turn input or environment differs")
            start_id = msg["id"]
        elif (
            method is None
            and direction == "recv"
            and msg.get("id") == start_id
            and "result" in msg
        ):
            turn_id = msg["result"]["turn"]["id"]
        elif direction == "send" and method == "turn/interrupt":
            if not turn_id or params.get("threadId") != thread or params.get("turnId") != turn_id:
                raise ValueError("Interrupt addressed a different native turn")
            cancellable.update(dispatches.values())
        elif method in ("item/completed", "item/tool/call", "turn/completed"):
            event_turn = (
                params["turn"]["id"] if method == "turn/completed" else params["turnId"]
            )
            if (
                not turn_id
                or event_turn != turn_id
                or params["threadId"] != thread
                or completed
            ):
                raise ValueError("Codex event from wrong turn or session")
            if method == "item/tool/call":
                if (
                    params["tool"] not in allowed
                    or msg["id"] in dispatches
                    or params["callId"] in calls
                ):
                    raise ValueError("Unexpected Codex tool")
                dispatches[msg["id"]] = params["callId"]
                calls[params["callId"]] = {
                    "tool": params["tool"],
                    "arguments": params["arguments"],
                }
            elif method == "turn/completed":
                completed = params["turn"]["status"] == "completed"
                interrupted_terminal = params["turn"]["status"] == "interrupted"
                failed_terminal = params["turn"]["status"] == "failed"
            else:
                item = params["item"]
                if item["type"] == "agentMessage":
                    final = item["text"]
                elif item["type"] == "dynamicToolCall":
                    call = calls.get(item["id"], {})
                    if not call or any(call[k] != item[k] for k in ("tool", "arguments")):
                        raise ValueError("Codex tool identity differs")
                    if any(call.get(k) != item[k] for k in ("success", "contentItems")):
                        # A host reply can cross the native cancellation of an in-flight
                        # call. Keep the actual reply in the journal; no model receipt
                        # exists for it once the matching turn interruption is confirmed.
                        if not (interrupted and item["id"] in cancellable
                                and item.get("status") == "failed" and item["success"] is False
                                and item["contentItems"] == []):
                            raise ValueError("Codex tool request or result differs from native completion")
                        native_cancellations.add(item["id"])
                    if call.get("done"):
                        raise ValueError("Duplicate tool completion")
                    call["done"] = True
                elif creation_mcp and item["type"] == "mcpToolCall" and item.get("server") == "creation":
                    if item["tool"] not in allowed or item["status"] != "completed":
                        raise ValueError("Invalid native creation MCP action")
                elif allow_empty_resource_listing and empty_resource_listing(item):
                    pass
                elif item["type"] not in (
                    "userMessage",
                    "reasoning",
                    "contextCompaction",
                    "plan",
                ):
                    raise ValueError("Unexpected native action " + item["type"])
        elif direction == "send" and "result" in msg:
            if msg["id"] not in dispatches:
                raise ValueError("Unmatched Codex tool response")
            calls[dispatches.pop(msg["id"])].update(msg["result"])
    if native_cancellations and not interrupted_terminal:
        raise ValueError("Tool cancellation lacks an interrupted terminal receipt")
    if failed:
        if start_id is None or not failed_terminal or completed or interrupted_terminal:
            raise ValueError("Provider failure lacks a failed native terminal receipt")
        return None
    if interrupted and not completed:
        # A deadline may cut off a pending call or the final response. All
        # observed requests, replies and completed actions were checked above.
        return None
    if (
        not completed
        or final is None
        or dispatches
        or not all(c.get("done") for c in calls.values())
    ):
        raise ValueError("Incomplete native Codex turn")
    return final


def interrupted_attempts(trace, listed):
    """Find dispatched attempts that terminated before the runner recorded a completed turn."""
    registry = trace / "threads.jsonl"
    if not registry.is_file():
        return []
    threads = {row["thread"] for row in read_messages(registry)}
    found = []
    for path in trace.glob("turn-*.jsonl"):
        number = path.stem.removeprefix("turn-")
        if not number.isdecimal() or int(number) in listed:
            continue
        for row in read_messages(path):
            msg = row["message"]
            if row.get("direction") == "send" and msg.get("method") == "turn/start":
                if msg.get("params", {}).get("threadId") in threads:
                    found.append(int(number))
                break
    return sorted(found)


def native_usage(run, meta):
    """Totals are cumulative per thread. Keep its last observation across user turns."""
    sessions = {}
    updates = 0
    tools = 0
    compact = 0
    missing = []
    attempts = [idx for entry in meta["turns"] for idx in entry["attempts"]]
    extra = interrupted_attempts(run / "trace", set(attempts)) if meta.get("status") == "technical_failure" else []
    for idx in [*attempts, *extra]:
        observed = False
        for row in read_messages(run / "trace" / f"turn-{idx}.jsonl"):
            msg = row["message"]
            method = msg.get("method")
            if method == "thread/tokenUsage/updated":
                params = msg["params"]
                thread = params["threadId"]
                total = params["tokenUsage"]["total"]
                previous = sessions.get(thread)
                if idx not in extra or previous is None or total["totalTokens"] >= previous["totalTokens"]:
                    sessions[thread] = total
                updates += 1
                observed = True
            elif method == "item/tool/call":
                tools += 1
            elif (
                method == "item/completed"
                and msg["params"]["item"]["type"] == "contextCompaction"
            ):
                compact += 1
        if not observed:
            missing.append(idx)
    result = {
        "usage_updates": updates,
        "tool_calls": tools,
        "compact_events": compact,
        "missing_usage_attempts": missing,
    }
    if extra:
        result["unsealed_attempts"] = extra
    if sessions and not missing:
        for field in (
            "inputTokens",
            "outputTokens",
            "cachedInputTokens",
            "reasoningOutputTokens",
            "totalTokens",
        ):
            result[field] = sum(v[field] for v in sessions.values())
    return result
