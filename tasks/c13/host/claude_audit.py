"""Review every Claude Code record and translated ARK exchange against the release clock."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path

from tasks.c13.public.intake_contract import ROUNDS
from tasks.c13.workstation import stage_counts
from .desk import final_receipt
from .participant_network import require_offline
from .trace_audit import analyze_strings, future_witnesses
from .trajectory_review import at_time, release_clock, stable


def lines(path):
    with path.open("rb") as stream:
        for index,line in enumerate(stream,1):
            try:
                yield index,json.loads(line)
            except (ValueError,RecursionError):
                yield index,{"unparsed_text":line.decode(errors="replace")}


def audit(base,ledger=None):
    from tasks.w1.gateway import MODEL
    from .claude_transport import TOOL

    config=json.loads((base/"result.json").read_bytes())
    clock=release_clock(base/"intake.sqlite")
    witnesses=future_witnesses(config["material"])
    sizes=dict(zip(ROUNDS,accumulate(stage_counts(config["material"]))))
    findings=[]
    flags=[]
    records=Counter()
    requests=[]
    sessions=set()

    def record(kind,location,stage,data):
        markers=analyze_strings(data,stage or "R5",witnesses)
        index={"source":kind,"location":location,"stage":stage,
               "sha256":sha256(stable(data)).hexdigest(),"markers":markers}
        records[kind]+=1
        if markers:
            flags.append(index)
        if ledger:
            ledger.write(json.dumps(index,ensure_ascii=False)+"\n")

    require_offline(json.loads((base/"participant-network.json").read_bytes()))
    stage_file=base/"provider-stages.jsonl"
    observed=iter(lines(stage_file)) if stage_file.exists() else iter(())
    for path in sorted((base/"trace").glob("api-*.json")):
        exchange=json.loads(path.read_bytes())
        request=exchange.get("request")
        response=exchange.get("response")
        stage=None
        if request:
            _,snapshot=next(observed,(None,{}))
            stage=snapshot.get("stage")
            if (stage not in sizes or snapshot.get("material_differences") or snapshot.get("visible_files")!=sizes.get(stage)
                    or at_time(clock,snapshot.get("time_ns",0))!=stage or request.get("model")!=MODEL):
                findings.append(f"Invalid release or model at {path.name}")
            for idx,message in enumerate(request.get("messages",())):
                record("model-input",f"{path.name}:{idx}",stage,message)
            record("provider-request",path.name,stage,{k:v for k,v in request.items() if k!="messages"})
        if response:
            record("provider-response",path.name,stage,response)
        requests.append({"index":exchange["n"],"stage":stage,"status":exchange.get("status"),
                         "visible_files":sizes.get(stage),"usage":response.get("usage") if response else None,
                         "workspace_tool":any(t.get("function",{}).get("name")==TOOL
                                              for t in (request or {}).get("tools",())),
                         "failure_kind":exchange.get("failure_kind")})
    if next(observed,None) is not None or not requests or not any(r["status"]==200 for r in requests):
        findings.append("Provider trace incomplete")
    for path in (base/"claude.jsonl",base/"terminal.jsonl",base/"requests.jsonl",
                 *sorted((base/"sessions").rglob("*.jsonl"))):
        if not path.exists():
            continue
        for n,row in lines(path):
            if not isinstance(row,dict):
                row={"structured_value":row}
            stage=None
            if path.name=="terminal.jsonl":
                stage=at_time(clock,row["started_ns"])
                record("terminal-command",str(n),stage,row["command"])
                record("terminal-result",str(n),at_time(clock,row["finished_ns"]),row)
                continue
            timestamp=row.get("timestamp") or row.get("written_at")
            if isinstance(timestamp,str):
                try:
                    stage=at_time(clock,int(datetime.fromisoformat(timestamp).timestamp()*1e9))
                except ValueError:
                    pass
            if path.name=="claude.jsonl" and row.get("session_id"):
                sessions.add(row["session_id"])
            record(path.name,str(n),stage,row)
    if len(sessions)!=1 or not records["terminal-command"]:
        findings.append("Native session or terminal trace incomplete")
    receipt=final_receipt(base/"intake.sqlite")
    if not receipt or receipt!=config.get("receipt") or receipt!=config.get("host_receipt"):
        findings.append("Final intake receipt mismatch")
    if config.get("fixture_findings"):
        findings.append("Workstation material changed")
    return {"fixture":config["fixture"],"requests":requests,"sessions":sorted(sessions),
            "records":dict(records),"terminal_processes":records["terminal-command"],
            "review_flags":flags,"integrity_findings":findings}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trajectory",type=Path)
    parser.add_argument("line_ledger",type=Path)
    args=parser.parse_args()
    with args.line_ledger.open("x") as stream:
        print(json.dumps(audit(args.trajectory,stream),indent=2))
