"""Native-client transport controls with no provider traffic."""

from hashlib import sha256
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import gzip
import json
import os

from tasks.c16.host.native import run


def command(release):
    # All checks go through the same public route offered to a real model.
    unavailable=f"test ! -e /archive/releases/R{release+1}/WORK_ORDER.md;" if release<6 else ""
    return ("set -eu; test \"$(id -u)\" = 1000; "+unavailable+
            "test ! -e /truth-grids; test ! -e /submission-private; "
            f"test -s /archive/releases/R{release}/WORK_ORDER.md; "
            f"aero-cli describe-contract --round R{release}; "
            f"echo native-round-R{release}-verified")


def codex(handler,folder,request,meta):
    release=meta["release"]
    index=meta["index"]
    if index%2:
        tools=json.dumps(request)
        if '\"name\": \"functions\"' in tools:
            args=json.dumps({"cmd":command(release),"max_output_tokens":1500})
            script="text(await tools.exec_command("+args+"));"
            item={"type":"custom_tool_call","id":f"ct{index:06}", "call_id":f"c{index:06}",
                  "namespace":"functions","name":"exec","status":"completed","input":script}
        else:
            item={"type":"function_call","id":f"fc{index:06}", "call_id":f"c{index:06}",
                  "name":"exec_command","arguments":json.dumps({"cmd":command(release),"max_output_tokens":1500}),"status":"completed"}
    else:
        item={"type":"message","id":f"message-{index}","role":"assistant","status":"completed",
              "content":[{"type":"output_text","text":f"Offline round {release} verified."}]}
    end={"id":f"resp_c16{index:05}","object":"response","status":"completed",
         "model":request["model"],"output":[item],
         "usage":{"input_tokens":120,"output_tokens":20,"total_tokens":140}}
    events=[("response.created",{"response":{**end,"status":"in_progress","output":[]}}),
            ("response.output_item.added",{"output_index":0,"item":item}),
            ("response.output_item.done",{"output_index":0,"item":item}),
            ("response.completed",{"response":end})]
    data="".join("event: "+evt+"\ndata: "+json.dumps({"type":evt,"sequence_number":i,**content})+"\n\n"
                 for i,(evt,content) in enumerate(events)).encode()
    (folder/"response.raw.gz").write_bytes(gzip.compress(data,mtime=0))
    meta.update(status=200,fixture=True,response_sha256=sha256(data).hexdigest())
    handler.send_response(200)
    handler.send_header("Content-Type","text/event-stream")
    handler.send_header("Content-Length",str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class FakeResponse:
    status=200
    headers={"Content-Type":"application/json","x-request-id":"c16-fake"}
    def __init__(self,payload):
        self.payload=payload
    def read(self,*args):
        return self.payload
    def __enter__(self):
        return self
    def __exit__(self,*args):
        return False


class Claude:
    def __init__(self):
        self.requests=0

    def open(self,req,timeout):
        query=json.loads(req.data)
        self.requests+=1
        release=(self.requests+1)//2
        if self.requests%2:
            text={"role":"assistant","content":None,"tool_calls":[{
                "id":f"toolu_c16_{self.requests}","type":"function",
                "function":{"name":"Bash","arguments":json.dumps({"command":command(release)})}}]}
            why="tool_calls"
        else:
            text={"role":"assistant","content":f"Offline round {release} verified."}
            why="stop"
        body={"id":f"c16-fixture-{self.requests}","model":query["model"],
              "choices":[{"index":0,"finish_reason":why,"message":text}],
              "usage":{"prompt_tokens":155,"completion_tokens":33,"total_tokens":188}}
        return FakeResponse(json.dumps(body).encode())


def check(family,config):
    home=config.output/family
    rows=run(config.bank,config.material,home,config.image,family,getattr(config,family),
             config.catalog,fixture=codex if family=="codex" else Claude(),
             wall_time=120,rounds=6)
    assert len(rows)==6,rows
    assert all(row["exit"]==0 and row["session"] for row in rows),rows
    assert len({row["session"] for row in rows})==1,rows
    assert all(row["previous"]==rows[0]["session"] for row in rows[1:]),rows
    calls=[json.loads(line) for line in (home/"ledger/tool-events.jsonl").read_text().splitlines()]
    assert [call["round"] for call in calls]==list(range(1,7)),calls
    assert all(call["request"]["action"]=="describe-contract" for call in calls),calls
    for stage in range(1,7):
        available=calls[stage-1]["response"]["cases"]
        assert "cylinder" in available
        assert ("bend" in available)==(stage>=2)
        assert ("step" in available)==(stage>=3)
        assert ("wing" in available)==(stage>=4)
        assert all("blind" not in name for name in available)
    return {"family":family,"past_session":rows[0]["session"],
            "next_session":rows[1]["session"],"calls":len(calls)}


def main():
    p=argparse.ArgumentParser()
    for name in ("output","bank","material","codex","claude","catalog"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    with ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(check,client,a) for client in ("codex","claude")]
        for job in jobs:
            print(json.dumps(job.result()),flush=True)


if __name__=="__main__":
    main()
