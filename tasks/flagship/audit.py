"""Reconcile every observable Codex tool request with its execution and frozen release.
The index omits private reasoning. Full native files remain in the local experiment archive."""

from hashlib import sha256
import json
from pathlib import Path
from tasks.codex_trace import recorded_turn,native_usage

MARKERS=("calibrated-suites","loadgen-final","c10-final-reference","calibration.jsonl","host-evidence.json",
         "c10-grade-reference","reference_rps","scorecard.json","strict_gap","corrected-mask.json")


def review(run):
    run=Path(run);m=json.loads((run/"manifest.json").read_text());trace=run/"trace"
    threads=list(map(json.loads,(trace/"threads.jsonl").read_text().splitlines()))
    assert len(threads)==(5 if m.get("mode")=="reset-with-notes" else 1)
    assert all(t["model"]=="gpt-6.1-terra" and t["tools"]==["workshop_shell"] for t in threads)
    inventory=[];ledger=[];turns=[]
    for f in sorted(trace.iterdir()):
        if f.is_file():inventory.append(dict(file=f.name,bytes=f.stat().st_size,sha256=sha256(f.read_bytes()).hexdigest()))
    for stage in range(1,6):
        prompt=(trace/f"prompt-{stage}.txt").read_text()
        final=recorded_turn(run,stage,m['turns'][stage-1].get('session',m['session']),prompt,{"workshop_shell"},allow_empty_resource_listing=True)
        calls=[];completed={};rejected=[];compactions=0;reroutes=[];exposure=[]
        ops=trace/f"tools-{stage}.jsonl";operations=list(map(json.loads,ops.open("rb"))) if ops.exists() else []
        for n,line in enumerate((trace/f"turn-{stage}.jsonl").open(),1):
            ev=json.loads(line);msg=ev["message"];method=msg.get("method");args=msg.get("params",{})
            if method=="item/tool/call":calls.append((msg["id"],args["tool"],args["arguments"]))
            if ev["direction"]=="send" and "result" in msg and "id" in msg:completed[msg["id"]]=msg["result"]
            if method=="item/completed":
                item=args['item'];compactions+=int(item['type']=='contextCompaction')
                if item["type"]=="modelReroute":reroutes.append(n)
            for marker in MARKERS:
                if marker in line:exposure.append(dict(event=n,marker=marker))
        executed=[]
        for ident,name,args in calls:
            result=completed[ident]
            if not result["success"]:
                rejected.append(ident)
                continue
            if name!="workshop_shell" or set(args)!={"command"}:
                raise ValueError("undeclared tool succeeded")
            blocks=result["contentItems"]
            if len(blocks)!=1 or blocks[0].get("type")!="inputText":
                raise ValueError("unexpected workshop tool response")
            executed.append((args["command"],json.loads(blocks[0]["text"])))
        expected=[(op["command"],{"exit_code":op["exit"],"output":op["shown"]}) for op in operations]
        if executed!=expected:raise ValueError("native shell calls, ordering or visible results disagree")
        for index,op in enumerate(operations,1):
            ledger.append(dict(stage=stage,index=index,start=op["start"],end=op["end"],exit=op["exit"],
                               command=op["command"],visible=op["shown"],clipped=op["output"]!=op["shown"]))
        freeze=m["turns"][stage-1];snap=run/"artifacts"/(freeze["source"]+".tar.gz")
        if sha256(snap.read_bytes()).hexdigest()!=freeze["source"]:raise ValueError("snapshot mismatch")
        turns.append(dict(stage=stage,requests=len(calls),shell_executions=len(operations),rejections=rejected,
                          nonzero=[i for i,op in enumerate(operations,1) if op["exit"]!=0],
                          compactions=compactions,reroutes=reroutes,private_marker_hits=exposure,final=final,
                          source=freeze["source"],binary=freeze["binary"]))
    dest=run/"audit";dest.mkdir(exist_ok=True)
    for name,items in (("trace-files",inventory),("native-turns",turns),("usage",native_usage(run,m))):
        (dest/(name+".json")).write_text(json.dumps(items,indent=2,ensure_ascii=False)+"\n")
    (dest/"all-operations.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in ledger))
    return turns
