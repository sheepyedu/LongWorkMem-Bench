"""Read the complete private trajectory and index each record with its release and provenance."""
import argparse
import base64
from bisect import bisect_right
from collections import Counter
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

from tasks.protocol import C13_LEGACY_MATERIAL
from .terminal_trace import messages
from .trace_audit import analyze_strings, future_witnesses, responses


def stable(value):
    return json.dumps(value,ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(",",":")).encode()


def release_clock(db):
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as cx:
        return [(n,t) for n,t in cx.execute("SELECT stage,published_ns FROM releases ORDER BY stage")]


def at_time(clock,nanos):
    idx=bisect_right([t for _,t in clock],nanos)
    return f"R{clock[idx-1][0]}" if idx else None


def expand(value):
    if isinstance(value,list):
        return [expand(x) for x in value]
    if isinstance(value,dict):
        record={}
        for k,v in value.items():
            if k in ("chunk","dataBase64") and isinstance(v,str):
                buf=base64.b64decode(v,validate=True)
                data={"bytes":len(buf),"sha256":hashlib.sha256(buf).hexdigest()}
                try:
                    data["text"]=buf.decode("utf-8")
                except UnicodeError:
                    pass
                record[k]=data
            else:
                record[k]=expand(v)
        return record
    return value


def recorded_times(path):
    last=0
    for line in path.read_bytes().splitlines():
        offset,t=json.loads(line)
        if not (offset>last and t>0):
            raise ValueError("Invalid terminal offset journal")
        last=offset
        yield offset,t


def build(base,dest):
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    records=Counter()
    flags=[]
    unique=set()
    decisions=[]
    clock=release_clock(base/"intake.sqlite")
    configuration=base/"configuration.json"
    info=json.loads(configuration.read_bytes()) if configuration.exists() else {}
    witnesses=future_witnesses(info.get("material",C13_LEGACY_MATERIAL))
    processes={}
    with gzip.open(dest/"events.jsonl.gz","xt",encoding="utf-8",compresslevel=1) as indices, \
            gzip.open(dest/"content.jsonl.gz","xt",encoding="utf-8",compresslevel=1) as content:
        def add(category,loc,data,stage=None,when=None,*,check=True):
            payload=stable(data)
            digest=hashlib.sha256(payload).hexdigest()
            if digest not in unique:
                content.write(json.dumps({"sha256":digest,"value":data},ensure_ascii=True)+"\n")
                unique.add(digest)
            index={"source":category,"location":loc,"sha256":digest,"stage":stage,"time_ns":when}
            # Cache findings by content and stage. Prefixes may reappear in every model request.
            if check and stage:
                key=(digest,stage)
                if key not in scans:
                    scans[key]=analyze_strings(data,stage,witnesses)
                if scans[key]:
                    flags.append({**index,"markers":scans[key]})
            indices.write(json.dumps(index,ensure_ascii=True)+"\n")
            records[category]+=1
        scans={}
        for folder in sorted((base/"requests").iterdir()):
            meta=json.loads((folder/"exchange.json").read_bytes())
            idx=meta["index"]
            stage=meta["stage"]
            when=meta["started_ns"]
            if at_time(clock,when)!=stage:
                raise ValueError(f"Release clock mismatch at model request {idx}")
            request=json.loads(gzip.decompress((folder/"request.json.gz").read_bytes()))
            inputs=request.pop("input",[])
            add("provider-request",str(idx),request,stage,when)
            for j,item in enumerate(inputs):
                add("model-input",f"{idx}.{j}",item,stage,when)
            _,events=responses(folder/"response.raw.gz",interrupted=bool(meta.get("transport_error")))
            for j,ev in enumerate(events):
                loc=f"{idx}.{j}"
                add("provider-response",loc,ev,stage,meta["finished_ns"])
                if ev.get("type")=="response.output_item.done" and ev.get("item",{}).get("type")=="message":
                    decisions.append({"request":idx,"stage":stage,"location":loc,"message":ev["item"]})
        for channel in sorted((base/"terminal-wire").iterdir()):
            methods={}
            for direction in ("commands","results"):
                times=iter(recorded_times(channel/(direction+".offsets.jsonl")))
                end,when=0,0
                for j,(offset,packet) in enumerate(messages(channel/(direction+".raw.gz"),offsets=True),1):
                    while offset>end:
                        end,when=next(times)
                    stage=at_time(clock,when)
                    if not stage:
                        raise ValueError("Terminal event predates initial release")
                    method=packet.get("method")
                    rpc=packet.get("id")
                    if direction=="commands" and rpc is not None:
                        methods[rpc]=method
                    linked=method or methods.get(rpc)
                    loc=f"{channel.name}/{direction}/{j}"
                    data=expand(packet)
                    add("terminal-"+direction,loc,{"method":linked,"packet":data},stage,when)
                    params=data.get("params",{})
                    pid=params.get("processId")
                    if not pid:
                        continue
                    entry=processes.setdefault(pid,{"events":[],"output_bytes":0,"stage":stage})
                    entry["events"].append(loc)
                    if method=="process/start":
                        entry.update(argv=params.get("argv"),cwd=params.get("cwd"),tool_call=params.get("metadata",{}).get("toolCallId"))
                    if method=="process/output":
                        entry["output_bytes"]+=params["chunk"]["bytes"]
                    if method=="process/exited":
                        entry["exit"]=params.get("exitCode")
        for path in sorted((base/"sessions").rglob("*.jsonl")):
            for j,raw in enumerate(path.open("rb"),1):
                val=json.loads(raw)
                when=datetime.fromisoformat(val["timestamp"].replace("Z","+00:00")).timestamp() if val.get("timestamp") else None
                nanos=round(when*1e9) if when else None
                add("native-session",f"{path.name}/{j}",val,at_time(clock,nanos) if nanos else None,nanos)
        for name in ("codex.jsonl","agent.log","requests.jsonl","egress/egress.jsonl","participant-network.json"):
            path=base/name
            if not path.exists():
                continue
            if name=="participant-network.json":
                add(name,"1",json.loads(path.read_bytes()),check=False)
                continue
            for j,raw in enumerate(path.open("rb"),1):
                try:
                    data=json.loads(raw)
                except (ValueError,UnicodeError):
                    data=raw.decode("utf-8","replace").rstrip()
                add(name,str(j),data,check=False)
        for path in sorted(base.glob("logs_*.sqlite")):
            with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as cx:
                cx.row_factory=sqlite3.Row
                for (table,) in cx.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                    identifier='"'+table.replace('"','""')+'"'
                    for j,row in enumerate(cx.execute("SELECT * FROM "+identifier),1):
                        data={k:(v.hex() if isinstance(v,bytes) else v) for k,v in dict(row).items()}
                        add("native-diagnostic",f"{path.name}/{table}/{j}",data,check=False)
    for name,value in (("assistant-messages",decisions),("processes",processes),("review-flags",flags)):
        (dest/(name+".json")).write_bytes(stable(value))
    summary={"records":dict(records),"unique_payloads":len(unique),"release_clock":clock,
             "model_messages":len(decisions),"terminal_processes":len(processes),"flags":len(flags)}
    (dest/"summary.json").write_bytes(stable(summary))
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(json.dumps(build(args.trajectory,args.output),indent=2))
