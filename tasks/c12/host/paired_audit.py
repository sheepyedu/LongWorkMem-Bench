"""Read every model exchange, tool journal and native session for the two C12 clients."""
import argparse
import base64
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from .terminal_trace import messages
from .trace_audit import analyze_strings, future_witnesses, responses
from .provider_relay import MODEL as TERRA
from tasks.w1.gateway import MODEL as FLASH


def read_lines(path):
    for line in path.read_bytes().splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            yield {"type":"non-json", "text":line.decode(errors="replace")}


def verify(value, secrets):
    if any(key in value for key in secrets):
        raise ValueError("A host credential was present in an audited record")


def audit(folder, secrets=()):
    result=json.loads((folder/"result.json").read_bytes())
    codex=result["model"]==TERRA
    if not codex and result["model"]!=FLASH:
        raise ValueError("Unexpected model")
    rows=[]
    witness=future_witnesses()
    session_ids=set()
    events=Counter()
    total=Counter()
    raw_checks=Counter()
    operational_flags=[]
    if codex:
        folders=sorted((folder/"requests").iterdir())
    else:
        folders=sorted((folder/"trace").glob("api-*.json"))
        stages=list(read_lines(folder/"stages.jsonl"))
        if len(folders)!=len(stages):
            raise ValueError("Incomplete upstream stage capture")
    for i,path in enumerate(folders,1):
        if codex:
            record=json.loads((path/"exchange.json").read_bytes())
            raw=gzip.decompress((path/"request.json.gz").read_bytes())
            data,stream=responses(path/"response.raw.gz")
            verify(raw,secrets)
            verify(data,secrets)
            if record["index"]!=i or hashlib.sha256(raw).hexdigest()!=record["request_sha256"] or hashlib.sha256(data).hexdigest()!=record["response_sha256"]:
                raise ValueError("Damaged provider capture")
            inp=json.loads(raw)
            state=stream[-1]
            end=state.get("type") or state.get("status")
            reply=state.get("response",{})
            captured_output=stream
            capture_hashes={"request_sha256":record["request_sha256"],"response_sha256":record["response_sha256"]}
            msgs=reply.get("output",[])
            use=reply.get("usage") or {}
            usage={"input":use.get("input_tokens",0),"cached":use.get("input_tokens_details",{}).get("cached_tokens",0),
                   "output":use.get("output_tokens",0),"reasoning":use.get("output_tokens_details",{}).get("reasoning_tokens",0)}
            stage=record["stage"]
            keys=[m.get("name") for m in msgs if m.get("type") in ("custom_tool_call","function_call")]
            check_config=inp["model"]==TERRA and (record["path"]!="/v1/responses" or inp.get("reasoning",{}).get("effort")=="high")
        else:
            raw=path.read_bytes()
            verify(raw,secrets)
            record=json.loads(raw)
            if record["n"]!=i:raise ValueError("Missing upstream exchange")
            inp=record.get("request",{})
            reply=record.get("response",{})
            captured_output=reply
            capture_hashes={"exchange_sha256":hashlib.sha256(raw).hexdigest()}
            choice=(reply.get("choices") or [{}])[0]
            end=choice.get("finish_reason") or record.get("failure_kind")
            use=reply.get("usage",{})
            usage={"input":use.get("prompt_tokens",0),"cached":use.get("prompt_tokens_details",{}).get("cached_tokens",0),
                   "output":use.get("completion_tokens",0),"reasoning":use.get("completion_tokens_details",{}).get("reasoning_tokens",0)}
            stage=stages[i-1]["stage"]
            keys=[t["function"]["name"] for t in choice.get("message",{}).get("tool_calls",[])]
            check_config=inp.get("model")==FLASH
        flags=analyze_strings(inp,stage,witness)
        if not check_config:operational_flags.append({"request":i,"configuration":False})
        rows.append({"index":i,"stage":stage,"status":record.get("status"),"end":end,"tools":keys,"usage":usage,
                     **capture_hashes,"input_flags":flags,"output_flags":analyze_strings(captured_output,stage,witness)})
        total.update(usage)
    log=folder/("codex.jsonl" if codex else "claude.jsonl")
    for rec in read_lines(log):
        verify(json.dumps(rec).encode(),secrets)
        events[rec.get("type","other")]+=1
        if rec.get("session_id"):session_ids.add(rec["session_id"])
    sessions=[]
    for f in sorted((folder/"sessions").rglob("*.jsonl")):
        count=0
        compactions=0
        for rec in read_lines(f):
            verify(json.dumps(rec).encode(),secrets)
            count+=1
            compactions+=rec.get("subtype")=="compact_boundary" or rec.get("type")=="compacted"
        sessions.append({"file":f.name,"records":count,"compaction_events":compactions,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()})
    if codex:
        for f in sorted((folder/"terminal-wire").glob("*/*.gz")):
            raw=gzip.decompress(f.read_bytes())
            verify(raw,secrets)
            for event in messages(f):
                raw_checks[f.name]+=1
                def transfers(v):
                    if isinstance(v,dict):
                        for k,val in v.items():
                            if k in ("dataBase64","chunk") and isinstance(val,str):
                                buf=base64.b64decode(val,validate=True)
                                verify(buf,secrets)
                                raw_checks["decoded_bytes"]+=len(buf)
                            else:transfers(val)
                    elif isinstance(v,list):
                        for x in v:transfers(x)
                transfers(event)
    else:
        for rec in read_lines(folder/"terminal.jsonl"):
            verify(json.dumps(rec).encode(),secrets)
            raw_checks["shell_calls"]+=1
            raw_checks["shell_nonzero"]+=int(rec["returncode"]!=0)
    return {"model":result["model"],"requests":rows,"totals":dict(total),"native_events":dict(events),
            "sessions":sessions,"native_session_ids":sorted(session_ids),"tool_transport":dict(raw_checks),
            "configuration_flags":operational_flags,"egress_events":sum(1 for _ in read_lines(folder/"egress/egress.jsonl")),
            "fixture_findings":result["fixture_findings"],"receipt":result.get("receipt"),
            "elapsed_seconds":result["elapsed_seconds"]}


if __name__=="__main__":
    import os
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    keys=[os.environ[k].encode() for k in ("ARK_API_KEY","AFFORDABLE_ROUTER_API_KEY") if os.environ.get(k)]
    report=audit(args.folder,keys)
    (args.folder/"paired-audit.json").write_text(json.dumps(report,indent=2)+"\n")
