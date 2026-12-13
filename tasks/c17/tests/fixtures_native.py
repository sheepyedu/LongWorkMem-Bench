"""Run the actual native transports against isolated, deterministic responses."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json

from tasks.c16.tests.fixtures_native import FakeResponse
from tasks.c17.host.native import MODELS,run
from tasks.c17.host.runtime import Runtime,hash_file,write_json


def command(release):
    later=f'test ! -e /archive/releases/R{release+1}/WORK_ORDER.md; ' if release<6 else ''
    return ('set -eu; test "$(id -u)" = 1000; test ! -e /private; '
            'test ! -e /submission-private; '+later+
            f'test -s /archive/releases/R{release}/WORK_ORDER.md; '
            f'forge-cli describe-contract --round R{release} --json')


def codex(handler,folder,request,meta):
    release,index=meta["release"],meta["index"]
    if index%2:
        arg=json.dumps({"cmd":command(release),"max_output_tokens":1400})
        if '"name": "functions"' in json.dumps(request):
            item={"type":"custom_tool_call","id":f"ffct{index}","call_id":f"ffc{index}",
                  "namespace":"functions","name":"exec","status":"completed",
                  "input":"text(await tools.exec_command("+arg+")); "}
        else:
            item={"type":"function_call","id":f"fffc{index}","call_id":f"ffc{index}",
                  "name":"exec_command","arguments":arg,"status":"completed"}
    else:
        item={"type":"message","id":f"ff-{index}","role":"assistant","status":"completed",
              "content":[{"type":"output_text","text":f"Offline R{release} workstation verified."}]}
    end={"id":f"resp_ff{index:05}","object":"response","status":"completed","model":request["model"],
         "output":[item],"usage":{"input_tokens":128,"output_tokens":24,"total_tokens":152}}
    steps=(("response.created",{"response":{**end,"status":"in_progress","output":[]}}),
           ("response.output_item.added",{"output_index":0,"item":item}),
           ("response.output_item.done",{"output_index":0,"item":item}),
           ("response.completed",{"response":end}))
    data="".join("event: "+event+"\ndata: "+json.dumps({"type":event,"sequence_number":n,**options})+"\n\n"
                 for n,(event,options) in enumerate(steps)).encode()
    (folder/"response.raw.gz").write_bytes(gzip.compress(data,mtime=0))
    meta.update(status=200,fixture=True,response_sha256=sha256(data).hexdigest())
    handler.send_response(200)
    handler.send_header("Content-Type","text/event-stream")
    handler.send_header("Content-Length",str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class Claude:
    def __init__(self):
        self.calls=0

    def __call__(self,request,timeout=None):
        self.calls+=1
        stage=(self.calls+1)//2
        if self.calls%2:
            content={"role":"assistant","content":None,"tool_calls":[
                {"id":f"toolu_ff_{self.calls}","type":"function","function":{
                    "name":"Bash","arguments":json.dumps({"command":command(stage)})}}]}
            why="tool_calls"
        else:
            content={"role":"assistant","content":f"Offline R{stage} workstation verified."}
            why="stop"
        answer={"id":f"ff-fixture-{self.calls}","model":MODELS["claude"],
                "choices":[{"index":0,"finish_reason":why,"message":content}],
                "usage":{"prompt_tokens":155,"completion_tokens":30,"total_tokens":185}}
        return FakeResponse(json.dumps(answer).encode())

    def open(self,request,timeout=None):
        return self(request,timeout)


def fixture(family,args):
    out=args.out/family
    cpus=tuple(map(int,getattr(args,f"{family}_cpus").split(",")))
    if len(cpus)!=4 or len(set(cpus))!=4:
        raise ValueError("configure four CPU indices per native fixture")
    runs=run(args.bank,out,Runtime(args.tools,cpus=cpus),family,getattr(args,family),args.catalog,
             args.java,args.jars,wall_time=120,fixture=codex if family=="codex" else Claude())
    assert len(runs)==6 and all(row["exit"]==0 for row in runs),runs
    assert len({row["session"] for row in runs})==1 and runs[0]["session"],runs
    assert all(row["previous"]==runs[0]["session"] for row in runs[1:]),runs
    rows=[json.loads(line) for line in (out/"ledger/tool-events.jsonl").read_bytes().splitlines()]
    assert [r["round"] for r in rows]==list(range(1,7)),rows
    assert all(r["request"]["action"]=="describe-contract" and r["response"]["exit"]==0 for r in rows)
    assert all("score" not in r["response"] and "points" not in r["response"] for r in rows)
    return {"client":family,"sequential_releases":len(rows),"native_sessions":1,
            "client_sha256":json.loads((out/"environment.json").read_bytes())["client_sha256"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("out","bank","tools","java","jars","codex","claude","catalog"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--codex-cpus",default="0,1,2,3")
    p.add_argument("--claude-cpus",default="4,5,6,7")
    args=p.parse_args()
    for name,value in vars(args).items():
        if isinstance(value,Path):
            setattr(args,name,value.resolve())
    args.out.mkdir(parents=True,exist_ok=False)
    with ThreadPoolExecutor(2) as pool:
        tests=list(pool.map(lambda family:fixture(family,args),MODELS))
    write_json(args.out/"fixture-receipt.json",{"verified":True,"clients":tests,
               "catalog_sha256":hash_file(args.catalog)})
    print(json.dumps(tests))


if __name__=="__main__":
    main()
