"""End-to-end native smoke sessions with stand-in Responses and Ark replies."""

import argparse
from collections import Counter
from pathlib import Path

from tasks.w1.gateway import anthropic, stream_events

from .gateway import ENDPOINTS, sse, visible_tool
from .native import run
from .replay import read_rows
from .scenario import wire

MIME = "text/event-stream"
USAGE = {"input_tokens": 700, "output_tokens": 25, "input_tokens_details": {"cached_tokens": 52},
         "total_tokens": 725}
STEPS = {
    1: (
        ("network_snapshot", {"detail": "full"}),
        ("preview_network", {"actions": [{"op": "line", "line": "West", "path": ["N01", "C01", "S01", "S03"]}],
                             "orders": [{"line": "West", "trains": ["T01"]}], "access_from": ["S03"]}),
        ("query_metro_vault", {"record_id": "MF-FIXTURE-FUTURE"}),
        ("edit_topology", {"actions": [{"op": "line", "line": "West", "path": ["N01", "C01", "S01", "S03"]}]}),
        ("dispatch_trains", {"orders": [{"line": "West", "trains": ["T01"]}]}),
        ("edit_topology", {"actions": [{"op": "portal", "portal": "Heron"}]}),
        ("tactical_notes", {"action": "write", "page": "fixture", "content": "Keep the signed bore certificate."}),
        ("weekly_telemetry", {"week": 1}),
        ("commit_window", {"window": 1}),
        ("commit_window", {"window": 1}),
    ),
    2: (
        ("tactical_notes", {"action": "read", "page": "fixture"}),
        ("network_snapshot", {"detail": "full"}),
        ("commit_window", {"window": 2}),
    ),
}


def test_responses(model, count, action):
    response = {"id": f"resp_s17_{count}", "object": "response", "created_at": 1, "model": model,
                "output": [], "status": "in_progress"}
    frames = [sse("response.created", {"response": dict(response)})]
    if action:
        name, namespace, args = action
        item = {"type": "function_call", "id": f"fc_s17_{count}", "call_id": f"call_s17_{count}", "name": name,
                "arguments": "", "status": "in_progress"}
        if namespace:
            item["namespace"] = namespace
        frames.append(sse("response.output_item.added", {"output_index": 0, "item": dict(item)}))
        item.update(arguments=wire(args), status="completed")
        frames.extend((sse("response.function_call_arguments.delta", {"item_id": item["id"], "output_index": 0,
                                                                     "delta": item["arguments"]}),
                       sse("response.function_call_arguments.done", {"item_id": item["id"], "output_index": 0,
                                                                    "arguments": item["arguments"]})))
    else:
        part = {"type": "output_text", "text": "Window sealed.", "annotations": []}
        item = {"type": "message", "role": "assistant", "id": f"msg_s17_{count}",
                "content": [], "status": "in_progress"}
        frames.append(sse("response.output_item.added", {"output_index": 0, "item": dict(item)}))
        fields = {"item_id": item["id"], "output_index": 0, "content_index": 0}
        frames.extend((sse("response.content_part.added", {**fields, "part": {**part, "text": ""}}),
                       sse("response.output_text.delta", {**fields, "delta": part["text"]}),
                       sse("response.content_part.done", {**fields, "part": part})))
        item.update(content=[part], status="completed")
    frames.append(sse("response.output_item.done", {"output_index": 0, "item": item}))
    response.update(status="completed", output=[item], usage=USAGE)
    frames.append(sse("response.completed", {"response": response}))
    return MIME, b"".join(frames), USAGE


class Stub:
    def __init__(self, family):
        self.family = family
        self.model = ENDPOINTS[family][1]
        self.step = Counter()

    def __call__(self, query, outgoing, route, window, count):
        if route.endswith("/compact"):
            output = {"id": "offline-compact", "object": "response.compaction", "created_at": 1,
                      "output": query["input"][-1:], "usage": USAGE, "model": self.model}
            return "application/json", wire(output).encode(), USAGE
        index = self.step[window]
        self.step[window] += 1
        steps = STEPS[window]
        action = None
        if index < len(steps):
            tool, args = steps[index]
            action = self.find(query.get("tools", []), tool, args)
        if self.family == "codex":
            return test_responses(self.model, count, action)
        if outgoing["model"] != self.model or outgoing["thinking"] != {"type": "disabled"}:
            raise AssertionError("Claude-to-Ark fixture did not use the expected model configuration.")
        usage = {"prompt_tokens": 700, "completion_tokens": 25, "prompt_tokens_details": {"cached_tokens": 52}}
        message = {"role": "assistant", "content": None if action else "Window sealed."}
        if action:
            message["tool_calls"] = [{"id": f"call_s17_{count}", "type": "function",
                                      "function": {"name": action[0], "arguments": wire(action[2])}}]
        reply = {"id": f"msg_s17_{count}", "model": self.model, "usage": usage,
                 "choices": [{"message": message, "finish_reason": "tool_calls" if action else "stop"}]}
        result = anthropic(reply, {})
        if query.get("stream"):
            return MIME, b"".join(sse(e["type"], e) for e in stream_events(result)), usage
        return "application/json", wire(result).encode(), usage

    @staticmethod
    def find(tools, action, args):
        if not {"detail", "actions", "access_from", "window", "content"}.issubset(
            {p for tool in tools for item in tool.get("tools", [tool])
             for p in item.get("parameters", item.get("input_schema", {})).get("properties", {})}
        ):
            raise AssertionError("The outbound native tool schema is incomplete.")
        for tool in tools:
            name = tool.get("name", "")
            if visible_tool(name) == action:
                return name, "", args
            if tool.get("type") == "namespace" and any(t.get("name") == action for t in tool["tools"]):
                return action, name, args
        raise AssertionError(f"Native client omitted fixture tool {action}.")


def exercise(family, output, binary, vault, catalog=None):
    report = run(family, output, binary, vault, catalog=catalog, fixture=Stub(family))
    calls = [row for row in read_rows(output / "referee" / "calls.jsonl") if row["entry"] == "call"]
    expectation = [tool for steps in STEPS.values() for tool, _ in steps]
    if [row["tool"] for row in calls] != expectation:
        raise ValueError("The offline fixture did not cross all native tool paths.")
    if calls[5]["result"].get("code") != "invalid_order" or calls[9]["result"].get("code") != "closed_window":
        raise ValueError("The fixture did not reject its bad service and duplicate seal.")
    if calls[10]["result"].get("content") != "Keep the signed bore certificate." or calls[2]["result"] != {"status": "not_found"}:
        raise ValueError("Fixture note continuity or the missing-record wire format failed.")
    if calls[1]["result"]["passenger_access"]["destinations"] != {"S03": ["C01", "N01", "S01"]}:
        raise ValueError("The native draft did not report passenger access.")
    provider = list(read_rows(output / "provider.jsonl"))
    if family == "codex" and {r.get("reasoning_effort") for r in provider
                              if r["route"] == "/v1/responses"} != {"high"}:
        raise ValueError("The native Codex fixture did not request high reasoning effort.")
    released = {**report, "passed": True, "native_tools": len(set(expectation)),
                "duplicate_seal_rejected": True, "invalid_order_rejected": True, "notes_persisted": True,
                "access_preview_verified": True,
                "requests_completed": sum(r.get("completed", False) for r in provider)}
    (output / "fixture.json").write_text(wire(released), encoding="utf-8")
    return released


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=ENDPOINTS)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--vault", required=True, type=Path)
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    print(wire(exercise(args.family, args.directory, args.binary, args.vault, args.catalog)))


if __name__ == "__main__":
    main()
