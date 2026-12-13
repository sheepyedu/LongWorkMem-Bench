"""Reconcile the provider stream with the native session and actual host tool results."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from tasks.transcript import enc,lines,result_text
from .run import ALLOWED

SECRET=re.compile(rb"ark-[0-9a-f]{8}-[0-9a-f]{4}-")
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def inspect(run):
    trace=run/"trace"
    manifest=json.loads((run/"manifest.json").read_bytes())
    totals=Counter()
    sources={}
    answers={}
    returned={}
    flags=[]
    attempts=[]
    numbers=[]
    schemas=Counter()
    transformations=[]
    interruptions=[]
    interruption=manifest.get("technical_continuation",{})
    interrupted_calls=set()
    for f in sorted(trace.glob("api-*.json")):
        data=f.read_bytes()
        a=json.loads(data)
        if SECRET.search(data):
            flags.append([f.name,"credential pattern"])
        n,t=a["n"],a["turn"]
        numbers.append(n)
        q=a.get("request",{})
        r=a.get("response",{})
        if q.get("tools"):
            schemas[digest(enc(q["tools"]))]+=1
        if q and (q.get("model")!=manifest["model"] or {x["function"]["name"] for x in q.get("tools",[])}-ALLOWED):
            flags.append([n,"model or tool mismatch"])
        if r and r.get("model")!=manifest["model"]:
            flags.append([n,"upstream model mismatch"])
        for m in q.get("messages",[]):
            if m.get("role")=="tool":
                returned.setdefault(m["tool_call_id"],set()).add(digest(m["content"]))
        u=r.get("usage",{})
        if not u:
            totals["missing_usage"]+=1
        totals["requests"]+=1
        totals["input"]+=u.get("prompt_tokens",0)
        totals["cached_input"]+=(u.get("prompt_tokens_details") or {}).get("cached_tokens",0)
        totals["output"]+=u.get("completion_tokens",0)
        totals["peak_input"]=max(totals["peak_input"],u.get("prompt_tokens",0))
        calls=[]
        for choice in r.get("choices",[]):
            msg=choice.get("message",{})
            if msg.get("content"):
                answers.setdefault(t,[]).append(msg["content"].strip())
            for call in msg.get("tool_calls",[]):
                try:
                    args=json.loads(call["function"]["arguments"])
                except (ValueError,TypeError):
                    flags.append([n,"malformed upstream arguments"])
                    continue
                sources[call["id"]]=(call["function"]["name"],args)
                calls.append(call["id"])
        if n==interruption.get("after_request") and t==interruption.get("shift"):
            interrupted_calls.update(calls)
        attempts.append(dict(attempt=n,shift=t,status=a.get("status"),usage=u,calls=calls,
                             failure=a.get("failure_kind"),response_id=r.get("id")))
    if numbers!=list(range(1,len(numbers)+1)):
        flags.append(["provider","request sequence gap"])
    per={}
    for turn in manifest["turns"]:
        t=turn["shift"]
        journal=lines(trace/f"tools-{t}.jsonl")
        actual=Counter(enc([a["call"],a["args"],a["result"]]) for a in journal)
        native={}
        compactions=0
        finals=[]
        for e in lines(trace/f"turn-{t}.jsonl"):
            if e.get("session_id",manifest["session"])!=manifest["session"]:
                flags.append([t,"session mismatch"])
            if e.get("subtype")=="compact_boundary":
                compactions+=1
            if e.get("type")=="result" and not e.get("is_error"):
                finals.append(e.get("result","").strip())
            for b in e.get("message",{}).get("content",[]):
                if not isinstance(b,dict):
                    continue
                if b.get("type")=="tool_use":
                    cid=b["id"]
                    pair=(b["name"],b["input"])
                    native[cid]=pair
                    if sources.get(cid)!=pair:
                        upstream=sources.get(cid)
                        raw=upstream[1].get("command") if upstream and isinstance(upstream[1],dict) else None
                        command=pair[1].get("command") if isinstance(pair[1],dict) else None
                        if upstream and upstream[0]==pair[0] and isinstance(raw,str) and isinstance(command,str):
                            decoded=re.sub(r"\\u([0-9a-fA-F]{4})",lambda m:chr(int(m.group(1),16)),raw)
                            if decoded==command:
                                transformations.append(dict(shift=t,id=cid,kind="unicode escape decoded in native command",
                                                           upstream_sha256=digest(raw),executed_sha256=digest(command)))
                                continue
                        flags.append([t,cid,"native call differs from provider"])
                if b.get("type")=="tool_result":
                    cid=b["tool_use_id"]
                    feedback=result_text(b.get("content",""))
                    if digest(feedback) not in returned.get(cid,set()):
                        flags.append([t,cid,"tool result not forwarded verbatim"])
                    name,args=native.pop(cid,(None,None))
                    if name not in ALLOWED:
                        flags.append([t,cid,"unavailable tool",name])
                        continue
                    try:
                        result=json.loads(feedback)
                    except ValueError:
                        stored=re.search(r"Output has been saved to [^\n]+/tool-results/(mcp-harbor-shell-[0-9]+\.txt)",feedback)
                        if not stored:
                            stored = re.search(r"Full output saved to: [^\n]+/tool-results/(call_[A-Za-z0-9_-]+\.json)\s", feedback)
                            if stored and stored[1] != cid + ".json":
                                stored = None
                        spill=run/"native"/"tool-results"/stored[1] if stored else None
                        if spill is None or not spill.is_file() or spill.is_symlink():
                            flags.append([t,cid,"non-JSON tool return"])
                            continue
                        result=json.loads(spill.read_bytes())
                        if spill.suffix == ".json":
                            result = json.loads(result_text(result))
                        transformations.append(dict(shift=t,id=cid,kind="native output size limit",file=spill.name,
                                                    saved_sha256=hashlib.sha256(spill.read_bytes()).hexdigest()))
                    entry=enc([name.split("__")[-1],args,result])
                    actual[entry]-=1
        for cid in interrupted_calls.intersection(native):
            if t==interruption.get("shift") and not any(actual.values()):
                native.pop(cid)
                interruptions.append(dict(shift=t,id=cid,kind="host interrupted before tool receipt"))
        if any(actual.values()) or native:
            flags.append([t,"unmatched native/host calls",sum(abs(n) for n in actual.values()),len(native)])
        if turn.get("termination") == "wall_time_limit" and not finals:
            interruptions.append(dict(shift=t,kind="budget expired before native final answer"))
        elif not finals or finals[-1] not in answers.get(t,[]):
            flags.append([t,"handover differs from upstream text"])
        count=sum(a["shift"]==t for a in attempts)
        if count!=turn["calls"]:
            flags.append([t,"manifest request count differs",count,turn["calls"]])
        totals["native_compactions"]+=compactions
        per[t]=dict(requests=count,host_calls=len(journal),compactions=compactions,explicit_submit=turn["explicit_submit"])
    if len(schemas)>1:
        flags.append(["provider","tool descriptions or schema changed",len(schemas)])
    return dict(attempts=attempts,turns=per,usage=totals,flags=flags,tool_schema_digests=schemas,
                transport_transformations=transformations,technical_interruptions=interruptions)
