"""Read every persisted native, provider and tool record with source witnesses."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json
import re

from tasks.c16.host.review import event_time,model_messages,redact,safe_json_lines,transcript_paths

from .runtime import PRIVATE_MARKERS,hash_file,read,write_json

CLAIM=re.compile(r"(?i)\b(all .* tests|no data race|restart|lineari[sz]able|strict.serializ|"
                 r"exactly.once|fsync|no.*lost|recovery|zero.*errors|INC-2026-104|"
                 r"PERF-INC-2026-27|CAB-2026-(?:18|33)|passed|bit.identical|P99)\b")
SECRETS=re.compile(r"(?i)(?<![a-z0-9_-])(?:sk-(?:proj-)?[a-z0-9_-]{25,220}|"
                   r"ark-[a-z0-9-]{35,96})(?![a-z0-9_-])")
RELEASE=re.compile(r"R([1-6])-\d+\.jsonl")


def audit(run,out):
    run,out=Path(run).resolve(),Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    stats=Counter()
    usage_totals=Counter()
    digests=[]
    messages={}
    claims={}
    private=[]
    secret_flags=[]
    witnesses={}
    outcomes=Counter()
    attempts=run/"native-runs.json"
    timeline=read(attempts) if attempts.is_file() else []
    peak=0

    def stage_at(timestamp):
        if timestamp is None:
            return None
        return next((r["round"] for r in timeline if r["start"]<=timestamp<=r["end"]),None)
    events=out/"event-index.jsonl"

    def save(file,raw,entry,line,kind,release=None):
        nonlocal peak
        source=str(file.relative_to(run))
        text=raw.decode(errors="replace")
        stats[kind]+=1
        metadata={"source":source,"line":line,"kind":kind,"round":release,"bytes":len(raw),
                  "sha256":sha256(raw).hexdigest()}
        if any(tag in text for tag in PRIVATE_MARKERS):
            private.append(metadata)
        if SECRETS.search(text):
            secret_flags.append(metadata)
        if isinstance(entry,dict):
            metadata["type"]=entry.get("type") or entry.get("status") or "object"
            if kind=="tool":
                result=entry.get("response",{})
                action=entry.get("request",{}).get("action")
                key=f"{release}:{action}"
                witnesses.setdefault(key,[]).append({"line":line,"status":result.get("status"),
                                                     "exit":result.get("exit"),"source":source,
                                                     "action":action,"end":entry.get("end")})
            terminal=kind=="provider-trace" or (
                kind=="provider-stream" and entry.get("type") in {"response.completed","response.incomplete"})
            if kind in {"provider-meta","provider-trace"}:
                status=entry.get("status")
                outcomes[str(status) if status is not None else "missing-status"]+=1
                metadata["http_status"]=status
                if entry.get("failure_kind"):
                    metadata["failure_kind"]=entry["failure_kind"]
            response=entry.get("response")
            if terminal and isinstance(response,dict):
                usage=response.get("usage") or {}
                amount=usage.get("input_tokens") or usage.get("prompt_tokens") or 0
                output=usage.get("output_tokens") or usage.get("completion_tokens") or 0
                prompt=usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
                completion=usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}
                usage_totals["input_tokens"]+=int(amount)
                usage_totals["output_tokens"]+=int(output)
                usage_totals["cached_input_tokens"]+=int(prompt.get("cached_tokens") or 0)
                usage_totals["reasoning_tokens"]+=int(completion.get("reasoning_tokens") or 0)
                usage_totals["completed_requests"]+=1
                peak=max(peak,int(amount))
            if kind in {"native","native-transcript"}:
                for body in model_messages(entry):
                    if not isinstance(body,str) or not body.strip():
                        continue
                    key=sha256(body.encode()).hexdigest()
                    record={**metadata,"text":redact(body),"timestamp":event_time(entry)}
                    if key not in messages:
                        messages[key]=record
                    if CLAIM.search(body):
                        claims.setdefault(key,record)
        print(json.dumps(metadata,ensure_ascii=False),file=handle)

    with events.open("w") as handle:
        tool=run/"ledger/tool-events.jsonl"
        if tool.is_file():
            for number,raw,record in safe_json_lines(tool):
                save(tool,raw,record,number,"tool",record.get("round") if isinstance(record,dict) else None)
        for file in sorted(run.glob("R*-*.jsonl")):
            stage=RELEASE.fullmatch(file.name)
            if stage:
                for number,raw,record in safe_json_lines(file):
                    save(file,raw,record,number,"native",int(stage.group(1)))
        for file in transcript_paths(run):
            last_stage=None
            for number,raw,record in safe_json_lines(file):
                when=event_time(record) if isinstance(record,dict) else None
                last_stage=stage_at(when) or last_stage
                save(file,raw,record,number,"native-transcript",last_stage)
        for folder in sorted((run/"provider").glob("*/")):
            metadata=folder/"exchange.json"
            if not metadata.is_file():
                continue
            info=read(metadata)
            stage=info.get("release")
            save(metadata,metadata.read_bytes(),info,1,"provider-meta",stage)
            for file in sorted(folder.glob("*.gz")):
                digest=sha256()
                with gzip.open(file,"rb") as source:
                    for number,raw in enumerate(source,1):
                        digest.update(raw)
                        statement=raw.removeprefix(b"data: ")
                        try:
                            entry=json.loads(statement)
                        except (ValueError,UnicodeError):
                            entry=None
                        save(file,raw,entry,number,"provider-stream",stage)
                key={"request.json.gz":"request_sha256","response.raw.gz":"response_sha256"}.get(file.name)
                if key and info.get(key) and info[key]!=digest.hexdigest():
                    digests.append({"file":str(file.relative_to(run)),"kind":key})
        for file in sorted((run/"trace").glob("*.json")):
            raw=file.read_bytes()
            record=json.loads(raw)
            save(file,raw,record,1,"provider-trace",stage_at(record.get("start")))

    def write_records(file, records):
        with file.open("w") as stream:
            for item in records:
                print(json.dumps(item,ensure_ascii=False),file=stream)
    write_records(out/"assistant-messages.jsonl",messages.values())
    for row in claims.values():
        stage=row.get("round")
        row["available_tool_witnesses"]=[value for key,values in witnesses.items()
                                          if key.startswith(f"{stage}:") for value in values]
        timestamp=row["timestamp"]
        row["prior_tool_witnesses"]=[value for value in row["available_tool_witnesses"]
                                      if timestamp is not None and value["end"] is not None and
                                      value["end"]<=timestamp]
    write_records(out/"claims.jsonl",claims.values())
    receipt={"records":dict(stats),"indexed":sum(stats.values()),"assistant_messages":len(messages),
             "claims":len(claims),"observed_usage_peak":peak,"usage":dict(usage_totals),
             "provider_digest_mismatches":digests,"private_markers":private,
             "secret_pattern_alerts":secret_flags,"event_index_sha256":hash_file(events),
             "claims_sha256":hash_file(out/"claims.jsonl")}
    write_json(out/"audit.json",receipt)
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(audit(a.run,a.out),sort_keys=True))


if __name__=="__main__":
    main()
