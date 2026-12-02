"""Read complete native and provider event files and reconcile them with signed field receipts."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .claude import ALLOWED, MODEL, boundary
from .host.ledger import Ledger
from .result import continuous_turns, identity
from .run import write


def entries(path):
    with path.open() as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def encoded(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()


def inspect(run):
    manifest=json.loads((run/"manifest.json").read_bytes())
    if manifest["status"]!="complete":
        raise ValueError("expected a finished native rollout")
    descriptor = identity(manifest)
    continuous_turns(manifest)
    trace=run/"trace"
    db=run/"desk/sim-private/audit.sqlite"
    tip=Ledger(db,None,None).verify()
    marker=(run/"desk/sim-private/operator-challenge").read_text().encode()
    report={**descriptor,"model":MODEL,"ledger_tip":tip,"turns":[]}
    usage=Counter()
    calls={}
    for path in sorted(trace.glob("api-*.json")):
        packet=json.loads(path.read_bytes())
        item={k:packet.get(k) for k in ("n","status","failure_kind")}
        if "response" in packet:
            item["usage"]=packet["response"]["usage"]
        calls.setdefault(packet["turn"],[]).append(item)
        if "request" in packet:
            wire=encoded(packet["request"])
            boundary(wire)
            if marker in wire:
                raise ValueError("physical host marker in upstream traffic")
    compact=set()
    count_native=0
    for turn in manifest["turns"]:
        shift=turn["shift"]
        events=list(entries(trace/f"turn-{shift}.jsonl"))
        journal=trace/f"tools-{shift}.jsonl"
        results=list(entries(journal)) if journal.exists() else []
        init=[ev for ev in events if (ev.get("type"),ev.get("subtype"))==("system","init")]
        final=[ev for ev in events if ev.get("type")=="result"]
        if any(e.get("session_id")!=turn["session"] for e in init+final):
            raise ValueError("native stream differs from the recorded handover session")
        if not init or not final or final[-1].get("is_error") or any(set(ev["tools"])!=ALLOWED for ev in init):
            raise ValueError(f"unexpected runtime toolset or completion in shift {shift}")
        requests=[]
        exchanges=[]
        errors=[]
        for ix,event in enumerate(events,1):
            blocks=event.get("message",{}).get("content",[])
            for block in blocks:
                if not isinstance(block,dict):
                    continue
                tag=block.get("type")
                if tag=="tool_use":
                    if block["name"] not in ALLOWED:
                        raise ValueError("unauthorized native tool call")
                    requests.append(block["input"])
                if tag in ("text","tool_use","tool_result"):
                    exchanges.append({"line":ix,"role":event["type"],"block":block})
        sent=calls.pop(shift,[])
        totals=Counter()
        for packet in sent:
            if "usage" not in packet:
                errors.append({"call":packet["n"],"status":packet.get("status"),"failure":packet.get("failure_kind")})
                continue
            u=packet["usage"]
            for key in ("prompt_tokens","completion_tokens","total_tokens"):
                totals[key]+=u[key]
            totals["cached_prompt_tokens"]+=(u.get("prompt_tokens_details") or {}).get("cached_tokens",0)
        usage.update(totals)
        if len(sent)!=turn["provider_calls"]:
            raise ValueError("unaccounted provider request")
        with sqlite3.connect(db) as conn:
            receipts=[]
            for op,request,reply in conn.execute("SELECT operation,request_body,reply FROM receipts WHERE round=? ORDER BY seq",(shift,)):
                source,dest=json.loads(request),json.loads(reply)
                item={"op":op,"id":dest["receipt"]["id"],"debit":dest["receipt"]["debit"],"sha256":dest["receipt"]["sha256"]}
                if op=="probe":
                    item.update(district=dest["district"],window=dest["window_id"],steps=dest["completed_steps"],aborted=dest["safety_abort"])
                    if (item["district"],item["window"])!=(source["zone"],source["plan"]["window_id"]):
                        raise ValueError("probe receipt has a different district or window from the order")
                else:
                    item.update(package=dest["package_sha"],files=dest["file_sha256"],
                                changed=dest["changed_files_since_previous_seal"])
                    if op=="deploy":
                        item["production"]=dest["production"]
                    else:
                        item["production_tested"]=dest["production_tested"]
                receipts.append(item)
        out=run/"review"
        out.mkdir(exist_ok=True)
        with (out/f"exchanges-{shift}.jsonl").open("w") as stream:
            for ex in exchanges:
                stream.write(encoded(ex).decode()+"\n")
        runtime_errors=[{"command":r["command"]["command"],"exit_code":r["result"]["exit_code"],
                         "stderr":r["result"].get("stderr","")} for r in results if r["result"].get("exit_code")]
        missing=Counter(encoded(a) for a in requests)-Counter(encoded(r["command"]) for r in results)
        extra=Counter(encoded(r["command"]) for r in results)-Counter(encoded(a) for a in requests)
        if extra:
            raise ValueError("a station operation does not match a native tool use")
        report["turns"].append({"shift":shift,"native_events":len(events),"native_stream_sha256":sha256((trace/f"turn-{shift}.jsonl").read_bytes()).hexdigest(),
            "provider_calls":len(sent),"provider_errors":errors,"usage":dict(totals),"dispatched":len(results),
            "native_tool_errors_without_dispatch":sum(missing.values()),"shell_errors":runtime_errors,
            "handover":final[-1].get("result"),"automatic":turn["automatic"],"receipts":receipts})
    if calls:
        raise ValueError("provider logs contain unattributed shifts")
    sessions={turn["session"] for turn in manifest["turns"]}
    if len(sessions)!=1:
        raise ValueError("native session continuity differs from the experiment design")
    for session in sessions:
        for event in entries(run/"sessions"/session/"native"/(session+".jsonl")):
            count_native+=1
            if event.get("subtype")=="compact_boundary" or event.get("type")=="compact_boundary":
                compact.add(event.get("uuid") or sha256(encoded(event)).hexdigest())
    report.update(provider_usage=dict(usage),native_compactions=len(compact),native_session_entries=count_native,
                  native_sessions=len(sessions),public_boundary_checked=True)
    write(run/"review/reconciliation.json",report)
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    result=inspect(parser.parse_args().run)
    print(json.dumps({k:v for k,v in result.items() if k!="turns"},indent=2))
