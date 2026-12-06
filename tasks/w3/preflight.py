"""Exercise native Codex and Claude Code against a local deterministic provider."""
import argparse
from collections import Counter
from pathlib import Path

from .casebook import make
from .desk import Desk, read_jsonl
from .gateway import ArkReply, ENDPOINTS, StubReply, sse, translate_ark
from .native import coordinator, write_json
from .reference import Reference
from .sources import wire


def codex_reply(model,seq,call):
    base={"id":f"resp_harbor_{seq}","object":"response","created_at":1,"model":model,"output":[],"status":"in_progress"}
    result=[sse("response.created",{"response":base.copy()})]
    if call:
        name,namespace,arg=call
        item={"type":"function_call","id":f"fc_harbor_{seq}","call_id":f"call_harbor_{seq}",
              "name":name,"arguments":"","status":"in_progress"}
        if namespace:
            item["namespace"]=namespace
        result.append(sse("response.output_item.added",{"output_index":0,"item":item.copy()}))
        item.update(status="completed",arguments=wire(arg).decode())
        result.append(sse("response.function_call_arguments.delta",
                           {"item_id":item["id"],"output_index":0,"delta":item["arguments"]}))
        result.append(sse("response.function_call_arguments.done",
                           {"item_id":item["id"],"output_index":0,"arguments":item["arguments"]}))
    else:
        part={"type":"output_text","text":"The current desk action is accepted.","annotations":[]}
        item={"type":"message","id":f"msg_harbor_{seq}","role":"assistant","content":[],"status":"in_progress"}
        result.append(sse("response.output_item.added",{"output_index":0,"item":item.copy()}))
        fields={"item_id":item["id"],"output_index":0,"content_index":0}
        result.append(sse("response.content_part.added",{**fields,"part":{**part,"text":""}}))
        result.append(sse("response.output_text.delta",{**fields,"delta":part["text"]}))
        result.append(sse("response.content_part.done",{**fields,"part":part}))
        item.update(content=[part],status="completed")
    result.append(sse("response.output_item.done",{"output_index":0,"item":item}))
    base.update(status="completed",output=[item],usage={"input_tokens":300,"output_tokens":34,"total_tokens":334,
                "input_tokens_details":{"cached_tokens":0},"output_tokens_details":{"reasoning_tokens":0}})
    result.append(sse("response.completed",{"response":base}))
    return b"".join(result)


def claude_reply(model,seq,call):
    adapter=ArkReply(model,300)
    result=[adapter.start()]
    stream=[{"model":model,"choices":[{"delta":{"reasoning_content":"Check the visible desk before committing."}}]}]
    if call:
        name,_,arg=call
        arguments=wire(arg).decode()
        stream.append({"choices":[{"delta":{"tool_calls":[{"index":0,"id":f"harbor_{seq}",
                      "function":{"name":name,"arguments":arguments[:8]}}]}}]})
        stream.append({"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":arguments[8:]}}]},
                                   "finish_reason":"tool_calls"}]})
    else:
        stream.append({"choices":[{"delta":{"content":"The desk action is accepted."},"finish_reason":"stop"}]})
    stream.append({"choices":[],"usage":{"prompt_tokens":300,"completion_tokens":32}})
    for item in stream:
        result.extend(adapter.accept(item))
    result.extend(adapter.finish())
    return b"".join(result)



class Fixture:
    def __init__(self, family):
        self.family = family
        self.step = Counter()
        self.calls = []
        self.efforts = set()
        self.schemas = 0
        book = make()
        ref = Reference(book)
        first = book.shifts[0].cases[0]
        claim_sample, _ = ref.adjudicate(1, first.claim, first.legacy)
        booking = next(choice for choice in ref.schedule(1) if choice["action"] == "BOOK"
                       and ref.attendance(2)[choice["id"]] == "DISPENSE")
        request = booking["id"]
        self.plans = {
            1: [("desk_status", {}), ("list_files", {"prefix": "R01/"}),
                ("read_files", {"files": [{"path": "R01/Payer/intake.csv", "start": 3, "length": 61},
                                         "R24/Payer/intake.csv", "score.py"]}),
                ("notes", {"op": "write", "key": "fixture", "text": "Prior consent retained."}),
                ("post_batch", {"kind": "intake", "batch_id": "R1-claim", "rows": [claim_sample]}),
                ("post_batch", {"kind": "schedule", "batch_id": "R1-book", "rows": [booking]})],
            2: [("notes", {"op": "read", "key": "fixture"}),
                ("post_batch", {"kind": "attendance", "batch_id": "R2-arrive", "rows": [
                    {"id": request, "action": "DISPENSE", "reservation": f"RSV-{request}"}]})],
            8: [("desk_status", {"section": "balance"}),
                ("attest", {"net_posted_cents": 0, "closing_paid_cents": 0, "initial_receipts": 0,
                            "audit_receipts": 0, "live_reservations": 0, "released_or_expired": 0})],
        }

    def __call__(self, payload, route, shift):
        if route.endswith("count_tokens"):
            return StubReply(200, "application/json", wire({"input_tokens": 300}))
        if route.endswith("/compact"):
            return StubReply(200, "application/json", wire({"id": "fixture-compact", "object": "response.compaction",
                             "created_at": 1, "output": payload["input"][-1:]}))
        if self.family == "codex":
            self.efforts.add(payload.get("reasoning", {}).get("effort"))
        tools = payload.get("tools")
        if tools:
            assert b'"ingredient_rxcui"' in wire(tools) and b'"waste_units"' in wire(tools)
            self.schemas += 1
        sequence = self.step[shift]
        self.step[shift] += 1
        decisions = self.plans.get(shift, [("desk_status", {})])
        call = None
        if sequence < len(decisions):
            name, args = decisions[sequence]
            call = self.find(payload, name, args)
            self.calls.append((shift, name))
        model = ENDPOINTS[self.family][1]
        ordinal = sum(self.step.values())
        if self.family == "claude":
            translated = translate_ark(payload)
            assert translated["model"] == model
            body = claude_reply(model, ordinal, call)
        else:
            body = codex_reply(model, ordinal, call)
        return StubReply(200, "text/event-stream", body)

    @staticmethod
    def find(payload, action, args):
        for descriptor in payload.get("tools", []):
            if descriptor.get("type") == "namespace":
                if any(x.get("name") == action for x in descriptor.get("tools", [])):
                    return action, descriptor["name"], args
            if descriptor.get("name", "").endswith("__" + action):
                return descriptor["name"], "", args
        raise ValueError(f"Fixture did not receive the authorized tool {action}")


def preflight(family, binary, catalog, output):
    fake = Fixture(family)
    result = coordinator(family, binary, catalog, output, stub=fake, window_count=8, timeout=150)
    events = [row for row in read_jsonl(output / "desk-events.jsonl") if row["event"] == "tool"]
    assert [(row["shift"], row["tool"]) for row in events] == fake.calls
    assert len({row["tool"] for row in events}) == 6 and fake.schemas
    reads = next(row["result"]["files"] for row in events if row["tool"] == "read_files")
    assert reads[0]["text"] and "error" in reads[1] and "error" in reads[2]
    assert all(row["result"]["ok"] for row in events)
    assert all(item["accepted"] for row in events if row["tool"] == "post_batch" for item in row["result"]["rows"])
    assert next(row["result"]["text"] for row in events if row["tool"] == "notes" and row["shift"] == 2)
    assert json_isolation(output)
    assert fake.efforts == ({"high"} if family == "codex" else set())
    report = {**result, "passed": True, "family": family, "calls": len(events), "schema_checks": fake.schemas,
              "observed_effort": sorted(fake.efforts)}
    write_json(output / "preflight.json", report)
    return report


def json_isolation(output):
    import json
    return json.loads((output / "isolation.json").read_bytes())["verified"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("family", choices=ENDPOINTS)
    cli.add_argument("output", type=Path)
    cli.add_argument("--binary", required=True, type=Path)
    cli.add_argument("--catalog", required=True, type=Path)
    args = cli.parse_args()
    print(wire(preflight(args.family, args.binary, args.catalog, args.output)).decode())
