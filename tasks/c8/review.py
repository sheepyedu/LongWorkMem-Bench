"""Index every native event and reconcile six frozen handovers with host receipts."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from ..codex_trace import native_usage,read_messages,recorded_turn
from .host.ledger import Ledger
from .result import continuous_turns, identity


def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))


def review(run):
    meta=json.loads((run/"manifest.json").read_text())
    descriptor = identity(meta)
    continuous_turns(meta)
    trace=run/"trace"
    if meta["status"]!="complete":
        raise ValueError("native rollout has no terminal manifest")
    db=run/"desk/sim-private/audit.sqlite"
    tip=Ledger(db,None,None).verify()
    marker=(run/"desk/sim-private/author-only").read_text()
    appendices=run/"review"
    appendices.mkdir(exist_ok=True)
    turns=[];histogram=Counter()
    with closing(sqlite3.connect(db)) as conn:
        for turn in meta["turns"]:
            n=turn["shift"]
            attempt,=turn["attempts"]
            transcript=trace/f"turn-{attempt}.jsonl"
            prompt=(trace/f"prompt-{n}.txt").read_text()
            answer=recorded_turn(run,attempt,turn["thread"],prompt,{"station_shell"})
            events=[];commands={}
            with (appendices/f"shift-{n}.jsonl").open("w") as book:
                for pos,row in enumerate(read_messages(transcript),1):
                    raw=canonical(row)
                    if marker in raw:
                        raise ValueError("a private host challenge entered the native transcript")
                    message=row["message"]
                    params=message.get("params",{})
                    method=message.get("method","server result")
                    histogram[method]+=1
                    entry={"line":pos,"direction":row["direction"],"method":method,
                           "sha256":sha256(raw.encode()).hexdigest()}
                    if method=="item/tool/call":
                        if params["tool"]!="station_shell":
                            raise ValueError("undeclared native tool")
                        key=message["id"]
                        commands[key]=params["arguments"]["command"]
                        entry["command"]=commands[key]
                    elif "result" in message and message.get("id") in commands:
                        entry["command"]=commands[message["id"]]
                        entry["result"]=message["result"].get("contentItems",[])
                        entry["transport_success"]=message["result"].get("success")
                    elif method in ("item/completed","item/started"):
                        item=params.get("item",{})
                        entry["item_type"]=item.get("type")
                        if method=="item/completed" and item.get("type") in ("agentMessage","reasoning","plan"):
                            entry["content"]={k:v for k,v in item.items() if k not in ("id","encryptedContent")}
                    elif method=="thread/tokenUsage/updated":
                        entry["usage"]=params["tokenUsage"]
                    elif method=="turn/completed":
                        entry["status"]=params["turn"]["status"]
                    book.write(canonical(entry)+"\n")
                    events.append(entry["sha256"])
            receipts=[]
            for op,body,encoded in conn.execute("SELECT operation,request_body,reply FROM receipts WHERE round=? ORDER BY seq",(n,)):
                req=json.loads(body);reply=json.loads(encoded)
                rec={"operation":op,"sha256":reply["receipt"]["sha256"],"debit":reply["receipt"]["debit"]}
                if op=="probe":
                    rec.update(district=req["zone"],window=req["plan"]["window_id"],
                               steps=reply["completed_steps"],safety_abort=reply["safety_abort"])
                elif op=="deploy":
                    rec["production"]=reply["production"]
                else:
                    rec["frozen_package"]=reply["package_sha"]
                receipts.append(rec)
            turns.append({"shift":n,"native_events":len(events),"tool_calls":len(commands),"answer":answer,
                "automatic":turn["automatic"],"receipts":receipts,
                "native_stream_sha256":sha256(transcript.read_bytes()).hexdigest(),
                "event_fingerprint":sha256("".join(events).encode()).hexdigest()})
    threads=[turn["thread"] for turn in meta["turns"]]
    if len(set(threads))!=1:
        raise ValueError("native thread boundaries differ from the declared intervention")
    provider=[]
    for row in read_messages(trace/"provider-requests.jsonl"):
        if row["model"]!=meta["model"] or row["tools"]!=["station_shell"]:
            raise ValueError("unexpected provider model or tool catalogue")
        provider.append(row)
    result={"tip":tip,"turns":turns,"event_counts":histogram,"model":meta["model"],"native_sessions":len(set(threads)),
            **descriptor,"usage":native_usage(run,meta),"provider_requests":len(provider)}
    target=appendices/"reconciliation.json"
    target.write_text(json.dumps(result,indent=2,ensure_ascii=False,sort_keys=True)+"\n")
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    report=review(parser.parse_args().run)
    print(json.dumps({**identity(report),"usage":report["usage"],
                      "events":sum(report["event_counts"].values())},indent=2))
