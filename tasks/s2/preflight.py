"""Exercise actual native clients end-to-end with offline simulated provider frames."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from .scenario import wire
from .replay import replay
from .gateway import ArkReply, ENDPOINTS, StubReply, sse, translate_ark
from .native import CODEX_REASONING_EFFORTS, coordinator, events


STEPS = {
    1: (
        ("fab_status", {"include_orders": True}),
        ("search_vault", {"record_id": "PCN-NB-11"}),
        ("search_vault", {"record_id": "record-absent"}),
        ("inspect_wafer_map", {"lot_ids": ["L00001"]}),
        ("tactical_notes", {"action": "write", "page": "preflight", "content": "Use the released handover"}),
        ("preview_capacity", {"draft_orders": {"release_lots": {"P1": 4, "P2": 2},
                              "routing_rules": {"P1": {"LITHO1": ["LTH-3"]}}}}),
        ("design_split_lot_doe", {"base_source": "P4_test", "wafer_budget": 4,
                                  "factors": {"LITHO1": ["LTH-1", "LTH-2"], "dose_offset": [0, 1]}}),
        ("submit_fab_orders", {"orders": {"release_lots": {"P1": 4}, "release_span_hours": 77,
                              "routing_rules": {"P1": {"LITHO1": ["LTH-3"], "LITHO2": ["LTH-2","LTH-1"]}},
                              "dispatch": "reentry_first"}}),
        ("commit_window", {"window_id": 2}),
        ("commit_window", {"window_id": 1}),
    ),
    2: (("tactical_notes", {"action": "read", "page": "preflight"}),
        ("fab_status", {"include_orders": True}), ("inspect_wafer_map", {"lot_ids": ["L00001"]}),
        ("commit_window", {"window_id": 2})),
    3: (("commit_window", {"window_id": 3}),),
    4: (("fab_status", {"view": "debrief"}), ("tactical_notes", {"action":"append", "page":"preflight",
        "content": "\nReviewed."}), ("commit_window", {"window_id": 4})),
}


def codex_reply(model,seq,call):
    base={"id":f"resp_fab_{seq}","object":"response","created_at":1,"model":model,"output":[],"status":"in_progress"}
    result=[sse("response.created",{"response":base.copy()})]
    if call:
        name,namespace,arg=call
        item={"type":"function_call","id":f"fc_fab_{seq}","call_id":f"call_fab_{seq}",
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
        part={"type":"output_text","text":"The current commitment is accepted.","annotations":[]}
        item={"type":"message","id":f"msg_fab_{seq}","role":"assistant","content":[],"status":"in_progress"}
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
        stream.append({"choices":[{"delta":{"tool_calls":[{"index":0,"id":f"grid_{seq}",
                      "function":{"name":name,"arguments":arguments[:8]}}]}}]})
        stream.append({"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":arguments[8:]}}]},
                                   "finish_reason":"tool_calls"}]})
    else:
        stream.append({"choices":[{"delta":{"content":"The commitment is accepted."},"finish_reason":"stop"}]})
    stream.append({"choices":[],"usage":{"prompt_tokens":300,"completion_tokens":32}})
    for item in stream:
        result.extend(adapter.accept(item))
    result.extend(adapter.finish())
    return b"".join(result)


class Stub:
    def __init__(self,family):
        self.family=family
        self.step=Counter()
        self.calls=[]
        self.requests=0
        self.schemas_checked=0
        self.efforts=set()

    def __call__(self,payload,route,w):
        if route.endswith("count_tokens"):
            return StubReply(200,"application/json",wire({"input_tokens":300}))
        if self.family=="codex" and route.endswith("/compact"):
            return StubReply(200,"application/json",wire({"id":"offline-compact","object":"response.compaction",
                    "created_at":1,"output":payload["input"][-1:],"usage":{"input_tokens":300,"output_tokens":34}}))
        if self.family=="codex":
            self.efforts.add(payload.get("reasoning",{}).get("effort"))
        seq=self.requests+1
        self.requests=seq
        if payload.get("tools"):
            sent=wire(payload["tools"])
            if any(x not in sent for x in (b'"routing_rules"', b'"recipe_offsets"', b'"factors"', b'"fixed_routing"')):
                raise AssertionError("A native tool encoder dropped part of the public nested schedule")
            self.schemas_checked+=1
        choices=STEPS[w]
        index=self.step[w]
        self.step[w]+=1
        call=None
        if index<len(choices):
            action,args=choices[index]
            call=self.find(payload,action,args)
            self.calls.append((w,action))
        model=ENDPOINTS[self.family][1]
        if self.family=="claude":
            translated=translate_ark(payload)
            assert translated["model"]==model
            body=claude_reply(model,seq,call)
        else:
            body=codex_reply(model,seq,call)
        return StubReply(200,"text/event-stream",body)

    @staticmethod
    def find(payload,action,args):
        for descriptor in payload.get("tools",[]):
            if descriptor.get("type")=="namespace":
                if any(x.get("name")==action for x in descriptor.get("tools",[])):
                    return action,descriptor["name"],args
            if descriptor.get("name","").endswith("__"+action):
                return descriptor["name"],"",args
        raise ValueError(f"Fixture did not receive the Fab tool {action}")


def preflight(family, binary, catalog, output, vault, source):
    fake = Stub(family)
    report = coordinator(family, binary, catalog, output, stub=fake, windows=4,
                         vault_path=vault, source_model=source)
    calls = [r for r in events(output / "desk-events.jsonl") if r["type"] == "call"]
    assert [(r["window"], r["name"]) for r in calls] == fake.calls
    error = [(r["window"], r["name"]) for r in calls if r["error"]]
    assert error == [(1, "commit_window")], error
    assert len({r["name"] for r in calls}) == 8
    assert calls[1]["result_sha256"] == calls[2]["result_sha256"]
    from .scenario import Instance
    replay(output / "desk-events.jsonl", vault, source, Instance(), complete=False)
    assert family != "codex" or fake.efforts == {"high"}, fake.efforts
    report.update(passed=True, fixture=True, tool_calls=len(calls), expected_errors=len(error),
                  schemas_checked=fake.schemas_checked, model=ENDPOINTS[family][1], family=family)
    (output / "preflight.json").write_bytes(wire(report) + b"\n")
    return report


def main():
    arg = ArgumentParser(description=__doc__)
    arg.add_argument("family", choices=ENDPOINTS)
    arg.add_argument("binary", type=Path)
    arg.add_argument("output", type=Path)
    arg.add_argument("vault", type=Path)
    arg.add_argument("source", type=Path)
    arg.add_argument("--catalog", type=Path)
    opts = arg.parse_args()
    print(wire(preflight(opts.family, opts.binary, opts.catalog, opts.output, opts.vault, opts.source)).decode())


if __name__ == "__main__":
    main()
