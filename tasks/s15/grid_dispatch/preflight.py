"""Exercise actual native clients end-to-end with offline simulated provider frames."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from .domain import BUILD,wire
from .gateway import ArkReply, ENDPOINTS, StubReply, sse, translate_ark
from .native import CODEX_REASONING_EFFORTS, coordinator, events


STEPS = {
    1:(
        ("grid_status",{"scope":"overview"}),
        ("query_vault",{"table":"iso_manuals_directives","query":"reservoir handbook"}),
        ("read_record",{"record_id":"ISO-DIRECTIVE-D195-BASIN-WEST-2"}),
        ("read_record",{"record_id":"ISO-WATER_RULES-H000-RESERVOIRS"}),
        ("notes",{"op":"write","name":"preflight-note","text":"Carry preseason water forward"}),
        ("powerflow_preview",{"draft_schedule":{"window":1},"day":1,"phase":"peak"}),
        ("submit_dispatch",{"payload":{"window":2}}),
        ("submit_dispatch",{"payload":{"window":1,"request_id":"offline-1"}}),
    ),
    2:(("notes",{"op":"read","name":"preflight-note"}),
       ("grid_status",{"scope":"debrief","window":1}),
       ("submit_dispatch",{"payload":{"window":2,"request_id":"offline-2",
                                     "default":{"unit_commitment":{"nuc 1":{"online":True,"target_mw":282}},
                                                "reserve_caps_mw":{"Gas-1":55},
                                                "storage_ceiling_pct":{"BESS-1":87},
                                                "demand_response":{"B13":40},
                                                "response_daily_mwh":{"S":420}},
                                     "market_and_hedges":{"energy_caps":[{"zone":"S","phase":"peak","mw":160}]}}})),
    3:(("notes",{"op":"delete","name":"preflight-note"}),
       ("submit_dispatch",{"payload":{"window":3,"request_id":"offline-3"}})),
}


def codex_reply(model,seq,call):
    base={"id":f"resp_grid_{seq}","object":"response","created_at":1,"model":model,"output":[],"status":"in_progress"}
    result=[sse("response.created",{"response":base.copy()})]
    if call:
        name,namespace,arg=call
        item={"type":"function_call","id":f"fc_grid_{seq}","call_id":f"call_grid_{seq}",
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
        item={"type":"message","id":f"msg_grid_{seq}","role":"assistant","content":[],"status":"in_progress"}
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
            if any(x not in sent for x in (b'"mitigations"',b'"evidence_record_ids"',b'"target_mw"',b'"energy_caps"',b'"response_daily_mwh"',b'"reserve_caps_mw"')):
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
        raise ValueError(f"Fixture did not receive the Grid tool {action}")


def preflight(family,binary,catalog,output,reasoning_effort=None):
    fake=Stub(family)
    report=coordinator(family,binary,catalog,output,stub=fake,windows=3,reasoning_effort=reasoning_effort)
    tool_rows=[r for r in events(output/"desk-events.jsonl") if r["event"]=="tool"]
    assert [(r["window"],r["tool"]) for r in tool_rows]==fake.calls
    rejected=[(r["window"],r["tool"]) for r in tool_rows if not r["result"]["ok"]]
    assert rejected==[(1,"read_record"),(1,"submit_dispatch")],rejected
    assert len({r["tool"] for r in tool_rows})==6 and fake.schemas_checked>=12
    if family=="codex":
        assert fake.efforts == {reasoning_effort or "high"},fake.efforts
        report["observed_reasoning_effort"]=fake.efforts.pop()
    report.update(passed=True,fixture=True,tool_calls=len(tool_rows),rejected_expected=len(rejected),
                  native_session=report["session"],archive_sealed=True,nested_schemas_verified=True,
                  model=ENDPOINTS[family][1],family=family)
    (output/"preflight.json").write_bytes(wire(report))
    return report


def main():
    arg=ArgumentParser(description=__doc__)
    arg.add_argument("family",choices=ENDPOINTS)
    arg.add_argument("output",type=Path)
    arg.add_argument("--binary",type=Path)
    arg.add_argument("--catalog",type=Path,default=BUILD/"clients"/"terra-catalog.json")
    arg.add_argument("--reasoning-effort",choices=CODEX_REASONING_EFFORTS)
    args=arg.parse_args()
    cli=args.binary or BUILD/"clients"/args.family
    print(wire(preflight(args.family,cli,args.catalog,args.output,reasoning_effort=args.reasoning_effort)).decode())


if __name__=="__main__":
    main()
