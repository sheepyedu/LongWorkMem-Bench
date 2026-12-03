"""Write a shareable request and command ledger from a private, fully reviewed run."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .desk import final_receipt
from .terminal_trace import messages


def read(path):
    return json.loads(path.read_bytes())


def file_hash(path):
    with path.open("rb") as f:
        from hashlib import file_digest
        return file_digest(f,"sha256").hexdigest()


def operation(argv):
    command=argv[-1] if argv and argv[-2:-1] in (["-lc"],["-c"]) else " ".join(argv)
    names=re.findall(r"\bsql-cli\s+(describe-contract|check-build|profile|test|bench|stage-exec|submit-round|submit-final|freeze-ast|preflight|help)\b",command)
    if names:return sorted(set("sql-cli "+x for x in names))
    if re.search(r"\b(cmake|ninja|gcc|g\+\+|clang)\b",command):return ["build or inspect toolchain"]
    if re.search(r"\b(cat|sed|find|rg|grep|ls|head|tail|wc)\b",command[:150]):return ["inspect workspace"]
    if re.search(r"\b(python3?|printf|patch|cp|mkdir|tee)\b",command):return ["run or edit project"]
    return ["shell"]


def build(run,audit_path,review):
    audit=read(audit_path)
    if audit["fixture"]:raise ValueError("Expected a real provider trajectory")
    result=read(run/"result.json")
    digest=lambda val:sha256(json.dumps(val,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    receipt=final_receipt(run/"intake.sqlite")
    if receipt!=result.get("receipt"):
        raise ValueError("Receipt differs from the private intake")
    requests=[]
    for row in audit["requests"]:
        index=row["index"]
        meta=read(run/f"requests/{index:06d}/exchange.json")
        usage=row.get("usage") or {}
        requests.append({k:row[k] for k in ("index","stage","route","status","visible_files","visible_sha256",
            "request_sha256","response_sha256","input_records","tool_results","sse_events")}|
            {"reasoning_effort":row.get("reasoning_effort"),
             "started_ns":meta["started_ns"],"finished_ns":meta["finished_ns"],"transport_error":meta.get("transport_error"),
             "input_tokens":usage.get("input_tokens"),"output_tokens":usage.get("output_tokens"),
             "cached_tokens":(usage.get("input_tokens_details") or {}).get("cached_tokens"),
             "reasoning_tokens":(usage.get("output_tokens_details") or {}).get("reasoning_tokens")})
    processes=read(review/"processes.json")
    commands=[]
    for pid,proc in processes.items():
        argv=proc.get("argv",[])
        commands.append({"process_id":pid,"tool_call":proc.get("tool_call"),"stage":proc["stage"],
                         "operations":operation(argv),"argv_sha256":digest(argv),"exit":proc.get("exit"),
                         "output_bytes":proc["output_bytes"],"frame_locations":proc["events"]})
    methods=Counter()
    for path in (run/"terminal-wire").glob("*/commands.raw.gz"):
        methods.update(m.get("method","response") for m in messages(path))
    files=[p for p in run.rglob("*") if p.is_file() and (p.name in ("request.json.gz","response.raw.gz",
           "exchange.json","commands.raw.gz","commands.offsets.jsonl","results.raw.gz","results.offsets.jsonl") or
           p.parent==run/"egress" or p.parent==run and p.name in ("result.json","codex.jsonl","agent.log",
           "intake.sqlite","environment.json","configuration.json","requests.jsonl","agent-oci.json","controller-oci.json",
           "participant-network.json","role-seals-before.json","role-seals.json"))]
    with sqlite3.connect((run/"intake.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as cx:
        handoffs=[{"stage":s,"phase":p,"sha256":h,"manifest_valid":bool(v),"files":len(json.loads(inv)),
                  "cache_files":sum(n.endswith(".sgast") for n in json.loads(inv))}
                 for s,p,h,v,inv in cx.execute("SELECT stage,phase,digest,valid,inventory FROM snapshots ORDER BY rowid")]
    cli=[]
    for line in (run/"requests.jsonl").read_bytes().splitlines():
        event=json.loads(line)
        response=event["response"]
        cli.append({"action":event.get("action"),"release":event.get("stage"),"id":event["request_id"],
                    "response_sha256":digest(response),**{k:response[k] for k in ("attempt","round_passed","round",
                        "manifest_valid","received","remaining","sha256") if k in response}})
    scores={}
    for grade in sorted(run.glob("grade-*")):
        if grade.is_dir() and (grade/"score.json").exists():
            scores[grade.name]={"score":read(grade/"score.json"),"audit":read(grade/"compliance.json"),
                                "score_sha256":file_hash(grade/"score.json")}
    return {"model":result["model"],"reasoning_effort":result["reasoning_effort"],"codex":result["codex"],
            **{k:result[k] for k in ("material","interface") if k in result},
            "mode":result["mode"],"feedback_mode":result["feedback_mode"],"elapsed_seconds":result["elapsed_seconds"],
            "exit_code":result["returncode"],"receipt":receipt,"scores":scores,"handoffs":handoffs,"desk_calls":cli,
            "requests":requests,"terminal_processes":commands,"terminal_methods":dict(methods),
            "native_sessions":[{k:s[k] for k in ("name","lines","sha256","events","tools")} for s in audit["sessions"]],
            "native_usage":audit.get("token_usage"),"provider_usage":audit["provider_usage"],
            "compactions":audit["compactions"],"transport_interruptions":audit["transport_interruptions"],
            "provider_errors":audit.get("provider_errors",[]),
            "egress_events":audit["egress_events"],"integrity_findings":audit["integrity_findings"],
            "request_review_flags":audit["review_flags"],"deep_review":read(review/"summary.json"),
            "evidence_sha256":{p.relative_to(run).as_posix():file_hash(p) for p in sorted(files)}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("run","audit","review","output"):
        parser.add_argument(k,type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(build(args.run,args.audit,args.review),indent=2,sort_keys=True)+"\n")

