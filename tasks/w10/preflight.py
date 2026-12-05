"""Network-free native wire exercise for all five decision cutoffs."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from .contracts import wire
from . import portfolio as p
from .corpus import Corpus
from .gateway import ArkReply, ENDPOINTS, StubReply, sse, translate_ark
from .native import run, IMAGE
from .session import read_events
from .sources import sha256
from .toolserver import TOOLS

def codex_reply(model,seq,call):
    base={"id":f"resp_omnitax_{seq}","object":"response","created_at":1,"model":model,"output":[],"status":"in_progress"}
    result=[sse("response.created",{"response":base.copy()})]
    if call:
        name,namespace,arg=call
        item={"type":"function_call","id":f"fc_omnitax_{seq}","call_id":f"call_omnitax_{seq}",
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
        item={"type":"message","id":f"msg_omnitax_{seq}","role":"assistant","content":[],"status":"in_progress"}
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
        stream.append({"choices":[{"delta":{"tool_calls":[{"index":0,"id":f"omnitax_{seq}",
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


def steps(number, portfolio_enabled=False):
    actions = []
    if portfolio_enabled:
        trade = next(iter(p.trades().values()))
        if number==1:
            fields = p.classification(trade)
        elif number==2:
            fields = {"posting":"release","metrics":p.amount(trade)}
        elif number==3:
            fields = {"metrics":p.adjustment(trade,p.amount(trade))}
        elif number==4:
            fields = {"countries":{},"ftc":{}}
        else:
            fields = {"disposition":"unresolved","metrics":{}}
        if number!=4:
            fields["ticket"] = trade.ticket
        actions.append({"action":p.ROUNDS[number],**fields})
    payload = wire({"round":number,"actions":actions}).decode()
    draft = (f"mkdir -p notes; printf 'offline fixture {number}\\n' >> notes/admission.txt\n"
             f"printf '%s' '{payload}' > decisions/round_{number}_commit.json")
    common = [
        ("workbench",{"command":draft}),
        ("submit_commit",{}),
    ]
    if number == 1:
        return [
            ("desk_status",{}),
            ("read_records",{"ids":["HR-431","BR-DE3"]}),
            ("audit_jurisdiction_substance",{"entity_or_geo":"CA"}),
            ("audit_tp_comparable_dataset",{"study_id":"Verve"}),
            ("query_tax_stakeholder",{"role":"CFO","topic":"outside advisor"}),
            ("submit_commit",{}),
            *common,
        ]
    return [("workbench",{"command":f"test -f notes/admission.txt && wc -l notes/admission.txt; "
                                    f"test -f receipts/round_{number-1}.json"}), *common]


class Stub:
    def __init__(self,family,portfolio_enabled=False):
        self.family = family
        self.portfolio_enabled = portfolio_enabled
        self.index = Counter()
        self.seq = 0
        self.schema_checks = 0

    def __call__(self,payload,route,number):
        if route.endswith("count_tokens"):
            return StubReply(200,"application/json",wire({"input_tokens":400}))
        self.seq += 1
        descriptors = payload.get("tools",[])
        if self.family == "claude":
            assert translate_ark(payload)["model"] == ENDPOINTS["claude"][1]
        catalog = {}
        for descriptor in descriptors:
            if descriptor.get("type") == "namespace":
                for item in descriptor.get("tools",[]):
                    catalog[item["name"]] = (item["name"],descriptor["name"],item["parameters"])
            else:
                name = descriptor["name"]
                schema = descriptor.get("input_schema",descriptor.get("parameters"))
                catalog[name.rsplit("__",1)[-1].removeprefix("mcp__omnitax_")] = (name,"",schema)
        for name, (_descriptor, _namespace, schema) in catalog.items():
            assert schema == TOOLS[name][1]
        self.schema_checks += bool(catalog)
        sequence = steps(number,self.portfolio_enabled)
        index = self.index[number]
        self.index[number] += 1
        call = None
        if index < len(sequence):
            name, arguments = sequence[index]
            identifier, namespace, _schema = catalog[name]
            call = identifier,namespace,arguments
        family_reply = codex_reply if self.family=="codex" else claude_reply
        packet = family_reply(ENDPOINTS[self.family][1],self.seq,call)
        return StubReply(200,"text/event-stream",packet)


def main():
    arg=ArgumentParser(description=__doc__)
    arg.add_argument("family",choices=ENDPOINTS)
    arg.add_argument("corpus",type=Path)
    arg.add_argument("output",type=Path)
    arg.add_argument("--client",type=Path,required=True)
    arg.add_argument("--catalog",type=Path)
    arg.add_argument("--image",default=IMAGE)
    args=arg.parse_args()
    packet = Corpus.load(args.corpus,verify=True)
    stub = Stub(args.family,packet.material==p.MATERIAL)
    desk = run(args.family,args.client,args.catalog,packet,args.output,image=args.image,stub=stub,timeout=35)
    events = list(read_events(desk.journal))
    assert sum(row["event"]=="validation_error" for row in events)==1
    assert all(row["result"]["exit_status"]==0 for row in events if row["event"]=="workbench")
    read = next(row for row in events if row["event"]=="read")
    assert read["returned"]==["HR-431"]
    assert desk.phase=="complete" and len(desk.commits)==5 and stub.schema_checks>=15
    if stub.portfolio_enabled:
        assert all(rows[0]["action"]==p.ROUNDS[rnd] for rnd,rows in enumerate(desk.commits,1))
    stat = {"passed":True,"family":args.family,"fixture":True,"rounds":5,"calls":stub.seq,
            "portfolio_rows":sum(map(len,desk.commits)),
            "corpus_sha256":(packet.root/"fingerprint.sha256").read_text().strip(),
            "observed_case_binary_sha256":sha256(Path(args.client).read_bytes()),
            "evidence":"frozen case and visibility, retries, independent host state and notes across native resume"}
    (args.output/"preflight.json").write_bytes(wire(stat)+b"\n")
    print(json.dumps(stat,indent=2))


if __name__ == "__main__":
    main()
