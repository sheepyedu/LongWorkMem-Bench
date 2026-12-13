"""Exercise both real native executables with a local offline model fixture."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from hashlib import sha256

from .gateway import ArkReply, ENDPOINTS, StubReply, sse, translate_ark
from .native import coordinator, events
from .replay import replay
from .rules import wire
from .scenario import Case

BATCH={"place_blocks":[{"id":"hold","kind":"SIEGE_GUN","at":[20,19],"ammo":"graphite"}],
       "lay_line":[{"id":"feed","kind":"COPPER_BELT","material":"graphite",
                    "source":"core","target":"hold","waypoints":[[22,23],[22,22]]}]}
STEPS={
    1:(("inspect_sector",{"sectors":["Q06","Q07"]}),
       ("query_codex",{"channel":"METEO_GRADIENT","record_id":"MET-25"}),
       ("query_codex",{"channel":"METEO_GRADIENT","record_id":"MET-NOT-HERE"}),
       ("preview_logistics_power",{"draft":BATCH}),
       ("build_and_route",BATCH),
       ("tactical_notes",{"action":"write","page":"fixture","content":"Feed the siege gun from the north branch."}),
       ("commit_window",{"window_id":2}),("commit_window",{"window_id":1})),
    2:(("midwave_tactics",{"targeting":[{"ids":["hold"],"mode":"ARMORED"}]}),
       ("inspect_sector",{"sectors":["Q02","Q06"],"layers":["live_enemies"]}),
       ("commit_window",{"window_id":2})),
    3:(("wave_telemetry",{"wave":1,"sections":["combat","industry"]}),("commit_window",{"window_id":3})),
    4:(("tactical_notes",{"action":"read","page":"fixture"}),("commit_window",{"window_id":4})),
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
            if any(x not in sent for x in (b'"lay_line"', b'"shared"', b'"toggle_breaker"', b'"draft"')):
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
        raise ValueError(f"Fixture did not receive the Bastion tool {action}")


def preflight(family,binary,catalog,output,vault):
    fake=Stub(family)
    report=coordinator(family,binary,catalog,output,vault_path=vault,stub=fake,windows=len(STEPS))
    calls=[]
    def read(line,row,value):
        if row["type"]=="call":
            calls.append((row["window"],row["tool"],value))
    replay(output/"desk-events.jsonl",vault,Case(),complete=False,observe=read)
    assert [(w,tool) for w,tool,_ in calls]==fake.calls
    assert [(w,tool) for w,tool,value in calls if "error" in value]==[(1,"commit_window")]
    assert calls[1][2]==calls[2][2]=={"records":[]}
    assert len({tool for _,tool,_ in calls})==8
    assert family!="codex" or fake.efforts=={"high"}
    report.update(passed=True,fixture=True,tool_calls=len(calls),schemas_checked=fake.schemas_checked,
                  family=family,binary_sha256=sha256(binary.read_bytes()).hexdigest(),
                  catalog_sha256=sha256(catalog.read_bytes()).hexdigest() if catalog else None)
    (output/"preflight.json").write_bytes(wire(report))
    return report


def main():
    arg=ArgumentParser(description=__doc__)
    arg.add_argument("family",choices=ENDPOINTS)
    for field in ("binary","output","vault"):
        arg.add_argument(field,type=Path)
    arg.add_argument("--catalog",type=Path)
    a=arg.parse_args()
    print(wire(preflight(a.family,a.binary,a.catalog,a.output,a.vault)).decode())


if __name__=="__main__":
    main()
