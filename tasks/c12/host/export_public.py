"""Export participant actions, observed tool results and sealed sources from a C12 session."""
import argparse
from collections import Counter, defaultdict, deque
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from .intake import restore
from .native_rollout import PROMPT
from .trace_audit import responses


def lines(path):
    for raw in path.read_bytes().splitlines():
        if raw.startswith(b"{"):
            yield json.loads(raw)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def compress(path, data):
    path.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))


def codex_events(run):
    call_request = {}
    requests = []
    for d in sorted((run/"requests").iterdir()):
        meta = json.loads((d/"exchange.json").read_bytes())
        wire, events = responses(d/"response.raw.gz")
        if digest(wire) != meta["response_sha256"]:
            raise ValueError("Response checksum mismatch")
        requests.append({k:meta[k] for k in ("index","stage","status","request_sha256","response_sha256")})
        for event in events:
            item = event.get("item") or {}
            if item.get("call_id"):
                call_request[item["call_id"]] = meta["index"]
    session, = (run/"sessions").rglob("*.jsonl")
    events = []
    for rec in lines(session):
        v = rec.get("payload",{})
        kind = v.get("type")
        if rec["type"] == "compacted":
            events.append({"event":"compaction"})
        elif rec["type"] != "response_item":
            continue
        elif kind == "message" and v.get("role") in ("user","assistant"):
            text = [c["text"] for c in v["content"] if c["type"] in ("input_text","output_text")]
            events.append({"event":"message","role":v["role"],"text":text})
        elif kind in ("custom_tool_call","custom_tool_call_output","function_call","function_call_output"):
            cid = v["call_id"]
            row = {"event":"tool_result" if kind.endswith("_output") else "tool_call","call_id":cid}
            if cid in call_request:
                row["request"] = call_request[cid]
            if row["event"]=="tool_call":
                row.update(tool=v["name"],arguments=v.get("input",v.get("arguments")))
            else:
                body=v["output"]
                row["output"] = body if isinstance(body,str) else [c["text"] for c in body if c.get("type") in ("input_text","output_text")]
            events.append(row)
    return events,requests


def claude_events(run):
    commands=defaultdict(deque)
    stages=list(lines(run/"stages.jsonl"))
    requests=[]
    for index,path in enumerate(sorted((run/"trace").glob("api-*.json")),1):
        raw=path.read_bytes()
        rec=json.loads(raw)
        if rec["n"]!=index:
            raise ValueError("Missing Flash exchange")
        requests.append({"index":index,"stage":stages[index-1]["stage"],"status":rec["upstream_status"],"exchange_sha256":digest(raw)})
        for item in rec["response"]["choices"][0]["message"].get("tool_calls",[]):
            cmd=json.loads(item["function"]["arguments"])["command"]
            commands[cmd].append(index)
    if len(requests)!=len(stages):
        raise ValueError("Missing provider stage")
    terminal=defaultdict(deque)
    for row in lines(run/"terminal.jsonl"):
        terminal[row["command"]].append((row["returncode"],row["output"]))
    events=[{"event":"message","role":"user","text":[PROMPT]}]
    pending={}
    for rec in lines(run/"claude.jsonl"):
        if rec["type"]=="system" and rec.get("subtype")=="compact_boundary":
            events.append({"event":"compaction"})
        if rec["type"] not in ("user","assistant"):
            continue
        for item in rec["message"]["content"]:
            if item["type"]=="text" and rec["type"]=="assistant":
                events.append({"event":"message","role":"assistant","text":[item["text"]]})
            if item["type"]=="tool_use":
                cid=item["id"]
                cmd=item["input"]["command"]
                idx=commands[cmd].popleft()
                pending[cid]=(cmd,idx)
                events.append({"event":"tool_call","tool":item["name"],"arguments":cmd,"call_id":cid,"request":idx})
            if item["type"]=="tool_result":
                cid=item["tool_use_id"]
                cmd,idx=pending.pop(cid)
                status,output=terminal[cmd].popleft()
                events.append({"event":"tool_result","output":output,"exit":status,"call_id":cid,"request":idx})
    if pending or any(commands.values()) or any(terminal.values()):
        raise ValueError("Unmatched shell calls")
    return events,requests


def export(run, dest):
    result=json.loads((run/"result.json").read_bytes())
    events,requests=(codex_events if (run/"codex.jsonl").is_file() else claude_events)(run)
    called=Counter(x["call_id"] for x in events if x["event"]=="tool_call")
    returned=Counter(x["call_id"] for x in events if x["event"]=="tool_result")
    if called!=returned:
        raise ValueError("Incomplete native transcript")
    dest.mkdir(parents=True,exist_ok=False)
    stream=b"".join(json.dumps(r,ensure_ascii=False).encode()+b"\n" for r in events)
    compress(dest/"transcript.jsonl.gz",stream)
    snapshots=[]
    for sid,stage,phase,valid in result["submissions"]:
        with TemporaryDirectory() as tmp:
            tree=Path(tmp)/"submission"
            restore(run/"intake.db",sid,tree)
            archive=io.BytesIO()
            inventory={}
            with tarfile.open(fileobj=archive,mode="w") as tar:
                for path in sorted(p for p in tree.rglob("*") if p.is_file()):
                    name=path.relative_to(tree).as_posix()
                    body=path.read_bytes()
                    info=tarfile.TarInfo(name)
                    info.mode=0o644
                    info.size=len(body)
                    tar.addfile(info,io.BytesIO(body))
                    inventory[name]=digest(body)
            fingerprint=digest(json.dumps(inventory,sort_keys=True,separators=(",",":")).encode())
            if not sid.endswith(fingerprint):
                raise ValueError("Receipt and source bundle differ")
            filename=f"{stage}-{phase}-{fingerprint[:12]}.tar.gz"
            compress(dest/filename,archive.getvalue())
            snapshots.append({"submission_id":sid,"manifest_valid":bool(valid),"stage":stage,
                              "file":filename,"file_sha256":digest((dest/filename).read_bytes())})
    summary={"model":result["model"],"elapsed_seconds":result["elapsed_seconds"],"requests":requests,
             "events":len(events),"tool_calls":sum(called.values()),"tool_results":sum(returned.values()),
             "compressed_transcript_sha256":digest((dest/"transcript.jsonl.gz").read_bytes()),"snapshots":snapshots}
    (dest/"manifest.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    export(args.run,args.destination)
