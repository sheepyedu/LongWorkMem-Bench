"""Publish the observable participant transcript and a separately verifiable local custody list."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
from tasks.codex_trace import read_messages
from .artifacts import sha
from .audit import review
from .desk import save


def dump(stream, value):
    stream.write(json.dumps(value,ensure_ascii=False,separators=(",",":"))+"\n")


def archive(run,target):
    run=Path(run).resolve();target=Path(target)
    turns=review(run)
    score=json.loads((run/"grading/score.json").read_bytes())
    if not target.is_dir():target.mkdir(parents=True)
    transcript=target/"visible-trajectory.jsonl.gz"
    with gzip.open(transcript,"wt",encoding="utf-8") as dst,gzip.open(target/"full-shell.jsonl.gz","wt",encoding="utf-8") as commands:
        for t in turns:
            stage=t["stage"];trace=run/"trace"
            dump(dst,{"stage":stage,"role":"user","message":(trace/f"prompt-{stage}.txt").read_text()})
            p=trace/f'tools-{stage}.jsonl'
            if p.exists():
                for k,r in enumerate(map(json.loads,p.open("rb")),1):dump(commands,{"stage":stage,"index":k,**r})
            ids={}
            for seq,ev in enumerate(read_messages(trace/f'turn-{stage}.jsonl'),1):
                msg=ev["message"];data=msg.get("params",{});method=msg.get("method")
                if method=="item/tool/call":
                    ids[msg["id"]]=data["callId"]
                    dump(dst,{"stage":stage,"event":seq,"tool_request":data['tool'],"id":data['callId'],"arguments":data["arguments"]})
                elif msg.get("id") in ids and ev["direction"]=="send" and "result" in msg:
                    dump(dst,{"stage":stage,"event":seq,"tool_result":ids[msg["id"]],**msg["result"]})
                elif method=="item/completed":
                    it=data["item"];kind=it["type"]
                    if kind=="agentMessage":dump(dst,{"stage":stage,"event":seq,"role":"assistant","message":it["text"]})
                    elif kind in ("contextCompaction","modelReroute","plan","mcpToolCall"):
                        dump(dst,{"stage":stage,"event":seq,"activity":kind,"detail":it if kind in ("plan","mcpToolCall") else None})
                elif method=="error" or "error" in msg:
                    dump(dst,{"stage":stage,"event":seq,"failure":msg.get("error",data)})
    for src,dst in (("manifest.json","manifest.json"),("audit/usage.json","usage.json"),
                    ("audit/native-turns.json","turns.json"),("audit/trace-files.json","trace-files.json"),
                    ("grading/score.json","grades.json")):
        shutil.copyfile(run/src,target/dst)
    # The transcript and code are separate; a later reproducer can request or
    # copy a precise original snapshot and replay without any inference call.
    custody=[]
    for scope in ("artifacts","releases","rebuild","receipts","grading","trace"):
        for f in sorted((run/scope).rglob('*')):
            if f.is_file():custody.append({"path":str(f.relative_to(run)),"bytes":f.stat().st_size,"sha256":sha(f)})
    save(target/"custody.json",custody)
    return {"total":score["total"],"turns":len(turns),"shell_operations":sum(t["shell_executions"] for t in turns)}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run");p.add_argument("target")
    a=p.parse_args();print(archive(a.run,a.target))
