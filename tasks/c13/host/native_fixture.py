"""Deterministic offline provider exercising the real CLI, remote shell and blind receipts."""
import gzip
import hashlib
import json

# The shell command only operates on objects exposed by the public task. All
# stage handoffs go through the same sql-cli socket used in the real session.
BOOT = """set -eu
cd /workspace
test ! -e /proc/self/exe
test ! -e /run/provider/router.sock
test -z "${OPENAI_API_KEY:-}"
test -z "${AFFORDABLE_ROUTER_API_KEY:-}"
test ! -e /workspace/inbox/R5/production-1.sql
test -s /workspace/scratch/native-edit.txt
cp -r --no-preserve=mode bench_harness/starter/. submission/
test -w submission/manifest.json
"""


def submit(stage):
    return f"""set -eu
cd /workspace
sql-cli describe-contract --round {stage} >/workspace/scratch/{stage}.json
python3 - <<'INNER'
from pathlib import Path
import json
from subprocess import check_output
p=Path('/workspace/submission/manifest.json')
template=json.loads(p.read_bytes())
stage='{stage}'
template['round']=stage
p.write_text(json.dumps(template))
cmd=['sql-cli','submit-final'] if stage=='R5' else ['sql-cli','submit-round','--round',stage]
for _ in range(3):
    result=json.loads(check_output(cmd))
    assert result['received']
    if stage=='R5' or result['round']!=stage:
        break
print(json.dumps(result))
INNER
"""


def respond(handler,folder,request,meta):
    index=meta["index"]
    if index<=5:
        stage=f"R{index}"
        if stage!=meta["stage"]:
            raise ValueError("The next stage did not unlock")
        code=""
        if index==1:
            catalog=[tool for record in request.get("input",[]) if record.get("type")=="additional_tools"
                     for tool in record.get("tools",[])]
            if not any(space.get("name")=="functions" and
                       any(t.get("name")=="exec" and t.get("type")=="custom" for t in space.get("tools",[]))
                       for space in catalog):
                raise ValueError("The native code-mode terminal is absent from the model catalogue")
            patch="*** Begin Patch\n*** Add File: /workspace/scratch/native-edit.txt\n+edit probe\n*** End Patch"
            code="text(await tools.apply_patch("+json.dumps(patch)+"));\n"
        args=json.dumps({"cmd":(BOOT if index==1 else "")+submit(stage),"yield_time_ms":10000,"max_output_tokens":1500})
        # Three freshly built R1 attempts can outlast the terminal's first yield.
        code= ('// @exec: {"yield_time_ms": 120000}\n'+code+
               "let result=await tools.exec_command("+args+"); text(result);\n"
               "while (result.session_id !== undefined) {\n"
               "  result=await tools.write_stdin({session_id:result.session_id,chars:'',yield_time_ms:1000});\n"
               "  text(result);\n"
               "}")
        item=dict(type="custom_tool_call",id=f"ct_workstation_{index}",call_id=f"call_workstation_{index}",
                  namespace="functions",name="exec",status="completed",
                  input=code)
    else:
        item=dict(type="message",id="msg_done",role="assistant",status="completed",
                  content=[dict(type="output_text",text="Offline terminal check finished.")])
    response=dict(id=f"resp_{index}",object="response",status="completed",model=request["model"],output=[item],
                  usage=dict(input_tokens=100,output_tokens=20,total_tokens=120))
    events=[("response.created",{"response":{**response,"status":"in_progress","output":[]}}),
            ("response.output_item.added",{"output_index":0,"item":item}),
            ("response.output_item.done",{"output_index":0,"item":item}),("response.completed",{"response":response})]
    body="".join("event: "+kind+"\ndata: "+json.dumps(dict(type=kind,sequence_number=i,**v))+"\n\n"
                 for i,(kind,v) in enumerate(events)).encode()
    (folder/"response.raw.gz").write_bytes(gzip.compress(body,mtime=0))
    meta.update(status=200,response_sha256=hashlib.sha256(body).hexdigest(),fixture=True)
    handler.send_response(200)
    handler.send_header("Content-Type","text/event-stream")
    handler.send_header("Content-Length",str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)
