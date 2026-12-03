"""Index every native model request, SSE output, session event and audited terminal exchange."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
from .terminal_trace import index as terminal_index
from .provider_relay import MODEL,ROUTES
from tasks.c13.workstation import release
from tasks.c13.public.intake_contract import ROUNDS

PRIVATE_MARKERS=("BandScore", "G_corr", "S0_compliance_and_build_gate", "g_corr_multiplier",
                 "/opt/c13-verifier", "c_core_cpu_ratio", "c13-sqlglot-private",
                 "snapshot_grade.py", "consignments_f47", "S3_relative_perf_and_memory",
                 "low_native_cpu_ratio", "optimizer_admitted", "g_corr", "frontier-anchor")
SECRET=re.compile(r"\bsk-[A-Za-z0-9_-]{28,}")
RECEIPT_FIELDS={"submission_id","sha256","received","manifest_valid"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strings(obj):
    if isinstance(obj,str):
        yield obj
    elif isinstance(obj,list):
        for value in obj:yield from strings(value)
    elif isinstance(obj,dict):
        for value in obj.values():yield from strings(value)


def future_witnesses():
    """Distinctive prose from unreleased tickets. Omit text shared with an earlier release."""
    seen=set()
    refs={}
    for stage in ROUNDS:
        current={}
        for rel,raw in release(int(stage[1:])).items():
            if not rel.endswith((".md",".py",".sql",".json")):
                continue
            for line in raw.decode().splitlines():
                line=line.strip()
                if len(line)<75 or line.startswith(("#","|","```","    ")):
                    continue
                if line not in seen:
                    current.setdefault(line,rel)
        refs[stage]=current
        seen.update(current)
    return refs


def analyze_strings(records,stage,witnesses):
    alerts=set()
    for raw in strings(records):
        # Nested JSON tool output can carry literal backslash-newline escapes.
        value=raw.replace("\\n","\n")
        for marker in PRIVATE_MARKERS:
            if marker in value:alerts.add("private-indicator:"+marker)
        if SECRET.search(value):alerts.add("credential-pattern")
        for later in ROUNDS[ROUNDS.index(stage)+1:]:
            for line,path in witnesses[later].items():
                if line in value:alerts.add("unreleased:"+later+"/"+path)
    return sorted(alerts)


def responses(path):
    data=gzip.decompress(path.read_bytes())
    if data.lstrip().startswith(b"{"):
        return data,[json.loads(data)]
    events=[]
    for packet in data.splitlines():
        if packet.startswith(b"data:"):
            payload=packet[5:].strip()
            if payload and payload!=b"[DONE]":events.append(json.loads(payload))
    return data,events


def audit(base):
    base=Path(base)
    result=json.loads((base/"result.json").read_bytes())
    witnesses=future_witnesses()
    report={"fixture":result["fixture"],"requests":[],"sessions":[],"egress_events":0,
            "integrity_findings":[],"review_flags":[],"token_usage":None,"compactions":0}
    for idx,folder in enumerate(sorted((base/"requests").iterdir()),1):
        meta=json.loads((folder/"exchange.json").read_bytes())
        raw=gzip.decompress((folder/"request.json.gz").read_bytes());request=json.loads(raw)
        stage=meta.get("stage")
        if stage not in ROUNDS:raise ValueError("Missing release observation for native request")
        if folder.name!=f"{idx:06d}" or meta["index"]!=idx or meta["request_sha256"]!=sha(raw):
            raise ValueError("Missing or altered native request")
        response,events=responses(folder/"response.raw.gz")
        if meta.get("response_sha256")!=sha(response):raise ValueError("Incomplete native response capture")
        inputs=request.get("input",[])
        alerts=analyze_strings(request,stage,witnesses)
        if meta.get("material_differences"):
            report["integrity_findings"].append(f"release inventory at request {idx}")
        if "visible_files" in meta and meta["visible_files"]!=(180,204,224,246,258)[ROUNDS.index(stage)]:
            report["integrity_findings"].append(f"release count at request {idx}")
        # A model can independently guess a term. Preserve direction and original
        # records for manual review before drawing a conclusion about disclosure.
        outbound=analyze_strings(events,stage,witnesses)
        if alerts or outbound:report["review_flags"].append({"request":idx,"input":alerts,"output":outbound})
        usage=None
        for ev in events:
            if ev.get("type")=="response.completed":usage=ev.get("response",{}).get("usage")
        report["requests"].append({"index":idx,"stage":stage,"status":meta.get("status"),
            "route":meta["path"],"request_sha256":sha(raw),"response_sha256":sha(response),
            "visible_files":meta.get("visible_files"),"visible_sha256":meta.get("visible_sha256"),
            "input_records":len(inputs),"tool_results":sum(v.get("type","").endswith("_output") for v in inputs),
            "sse_events":len(events),"usage":usage})
        effort=request.get("reasoning",{}).get("effort")
        if request.get("model")!=MODEL or (meta["path"]==ROUTES[0] and effort!="high"):
            report["integrity_findings"].append(f"unexpected model configuration at request {idx}")
        if meta.get("fixture",False)!=result["fixture"]:report["integrity_findings"].append(f"provider mode at {idx}")
    for path in sorted((base/"sessions").rglob("*.jsonl")):
        counts={};lines=0;tools=[];usage=None;digest=hashlib.sha256()
        with path.open("rb") as stream:
            for lines,raw in enumerate(stream,1):
                digest.update(raw);v=json.loads(raw);event=v["type"];p=v.get("payload",{})
                counts[event]=counts.get(event,0)+1
                if event=="response_item" and p.get("type") in ("function_call","custom_tool_call"):
                    tools.append({"line":lines,"type":p["type"],"name":p.get("name"),"call_id":p.get("call_id")})
                if event=="token_usage_record":usage=p.get("thread_token_usage")
                if event=="compacted":report["compactions"]+=1
        report["sessions"].append({"name":path.name,"lines":lines,"sha256":digest.hexdigest(),"events":counts,"tools":tools})
        if usage:report["token_usage"]=usage
    for line in (base/"egress/egress.jsonl").read_bytes().splitlines():
        json.loads(line);report["egress_events"]+=1
    receipt=result.get("receipt") or {}
    if set(receipt)!=RECEIPT_FIELDS or receipt.get("received") is not True:
        report["integrity_findings"].append("final blind receipt")
    if result.get("fixture_findings"):report["integrity_findings"].append("public material changed")
    if len(report["sessions"])!=1 or not report["requests"]:report["integrity_findings"].append("continuous session coverage")
    if (base/"terminal-wire").is_dir():report["terminal_channels"]=terminal_index(base/"terminal-wire")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    print(json.dumps(audit(p.parse_args().directory),indent=2))
