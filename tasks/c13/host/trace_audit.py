"""Index every native model request, SSE output, session event and audited terminal exchange."""
import argparse
import gzip
import hashlib
from itertools import accumulate
import json
from pathlib import Path
import re
from .terminal_trace import index as terminal_index
from .desk import final_receipt
from .provider_relay import MODEL,REASONING_EFFORTS,ROUTES
from .participant_network import require_offline
from tasks.protocol import C13_LEGACY_MATERIAL
from tasks.c13.workstation import release,stage_counts
from tasks.c13.public.intake_contract import ROUNDS

PRIVATE_MARKERS=("BandScore", "G_corr", "S0_compliance_and_build_gate", "g_corr_multiplier",
                 "/opt/c13-verifier", "c_core_cpu_ratio", "c13-sqlglot-private",
                 "snapshot_grade.py", "consignments_f47", "S3_relative_perf_and_memory",
                 "low_native_cpu_ratio", "optimizer_admitted", "g_corr", "frontier-anchor")
SECRET=re.compile(r"\b(?:sk|ark)-[A-Za-z0-9_-]{28,}")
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


def future_witnesses(material=C13_LEGACY_MATERIAL):
    """Distinctive prose from unreleased tickets. Omit text shared with an earlier release."""
    seen=set()
    earlier=[]
    refs={}
    for stage in ROUNDS:
        current={}
        texts=[]
        for rel,raw in release(int(stage[1:]),material=material).items():
            if not rel.endswith((".md",".py",".sql",".json")):
                continue
            decoded=raw.decode()
            texts.append(decoded)
            for line in decoded.splitlines():
                line=line.strip()
                if len(line)<75 or line.startswith(("#","|","```","    ")):
                    continue
                if line not in seen and not any(line in text for text in earlier):
                    current.setdefault(line,rel)
        refs[stage]=current
        seen.update(current)
        earlier.extend(texts)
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


def responses(path,*,interrupted=False):
    data=gzip.decompress(path.read_bytes())
    if data.lstrip().startswith(b"{") and not interrupted:
        return data,[json.loads(data)]
    events=[]
    packets=data.replace(b"\r\n",b"\n").replace(b"\r",b"\n").split(b"\n\n")
    for i,packet in enumerate(packets):
        lines=[line[5:].removeprefix(b" ") for line in packet.split(b"\n") if line.startswith(b"data:")]
        if not lines:
            continue
        payload=b"\n".join(lines).strip()
        if not payload or payload==b"[DONE]":
            continue
        try:
            events.append(json.loads(payload))
        except (ValueError,UnicodeError):
            if not interrupted or i!=len(packets)-1:
                raise
            events.append({"type":"wire.incomplete_event","captured_bytes":len(packet),
                           "sha256":sha(packet),"text":packet.decode("utf8","replace")})
    if data and not events:
        events.append({"type":"wire.http_body","text":data.decode("utf8","replace")})
    return data,events


def audit(base):
    base=Path(base)
    result=json.loads((base/"result.json").read_bytes())
    material=result.get("material",C13_LEGACY_MATERIAL)
    counts=dict(zip(ROUNDS,accumulate(stage_counts(material))))
    witnesses=future_witnesses(material)
    report={"fixture":result["fixture"],"requests":[],"sessions":[],"egress_events":0,
            "integrity_findings":[],"review_flags":[],"transport_interruptions":[],"provider_errors":[],
            "token_usage":None,"compactions":0}
    expected_effort=result.get("reasoning_effort","high")
    if expected_effort not in REASONING_EFFORTS:
        raise ValueError("Unknown Codex reasoning effort")
    if material!=C13_LEGACY_MATERIAL:
        try:
            require_offline(json.loads((base/"participant-network.json").read_bytes()))
        except (OSError,ValueError,KeyError,TypeError):
            report["integrity_findings"].append("participant network")
    for idx,folder in enumerate(sorted((base/"requests").iterdir()),1):
        meta=json.loads((folder/"exchange.json").read_bytes())
        raw=gzip.decompress((folder/"request.json.gz").read_bytes());request=json.loads(raw)
        stage=meta.get("stage")
        if stage not in ROUNDS:raise ValueError("Missing release observation for native request")
        if folder.name!=f"{idx:06d}" or meta["index"]!=idx or meta["request_sha256"]!=sha(raw):
            raise ValueError("Missing or altered native request")
        response,events=responses(folder/"response.raw.gz",interrupted=bool(meta.get("transport_error")))
        if meta.get("transport_error") or meta.get("client_disconnected"):
            report["transport_interruptions"].append({"request":idx,"error":meta.get("transport_error"),
                "client_disconnected":bool(meta.get("client_disconnected")),
                "trailing_fragments":sum(e.get("type")=="wire.incomplete_event" for e in events)})
        if meta.get("response_sha256")!=sha(response):raise ValueError("Incomplete native response capture")
        inputs=request.get("input",[])
        alerts=analyze_strings(request,stage,witnesses)
        if meta.get("material_differences"):
            report["integrity_findings"].append(f"release inventory at request {idx}")
        if "visible_files" in meta and meta["visible_files"]!=counts[stage]:
            report["integrity_findings"].append(f"release count at request {idx}")
        # A model can independently guess a term. Preserve direction and original
        # records for manual review before drawing a conclusion about disclosure.
        outbound=analyze_strings(events,stage,witnesses)
        if alerts or outbound:report["review_flags"].append({"request":idx,"input":alerts,"output":outbound})
        usage=None
        for ev in events:
            if ev.get("type")=="response.completed":
                final=ev.get("response",{})
                usage=final.get("usage")
                if final.get("model")!=MODEL:
                    report["integrity_findings"].append(f"unexpected provider response model at request {idx}")
            if ev.get("type") in ("error","response.failed","response.incomplete"):
                report["provider_errors"].append({"request":idx,"event":ev["type"]})
            if meta["path"]==ROUTES[1] and isinstance(ev.get("usage"),dict):
                usage=ev["usage"]
        effort=request.get("reasoning",{}).get("effort")
        report["requests"].append({"index":idx,"stage":stage,"status":meta.get("status"),"reasoning_effort":effort,
            "route":meta["path"],"request_sha256":sha(raw),"response_sha256":sha(response),
            "visible_files":meta.get("visible_files"),"visible_sha256":meta.get("visible_sha256"),
            "input_records":len(inputs),"tool_results":sum(v.get("type","").endswith("_output") for v in inputs),
            "sse_events":len(events),"usage":usage})
        if request.get("model")!=MODEL or (meta["path"]==ROUTES[0] and effort!=expected_effort):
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
    receipt=result.get("receipt")
    if not isinstance(receipt,dict):
        receipt={}
    if set(receipt)!=RECEIPT_FIELDS or receipt.get("received") is not True:
        report["integrity_findings"].append("final blind receipt")
    if receipt!=final_receipt(base/"intake.sqlite") or type(receipt.get("manifest_valid")) is not bool:
        report["integrity_findings"].append("desk seal and participant receipt differ")
    if result.get("fixture_findings"):report["integrity_findings"].append("public material changed")
    if len(report["sessions"])!=1 or not report["requests"]:report["integrity_findings"].append("continuous session coverage")
    billed=[r["usage"] for r in report["requests"] if r["usage"] is not None]
    report["provider_usage"]={"responses_with_usage":len(billed),"responses_without_usage":len(report["requests"])-len(billed),
        "input_tokens":sum(u.get("input_tokens",0) for u in billed),
        "output_tokens":sum(u.get("output_tokens",0) for u in billed),
        "cached_input_tokens":sum((u.get("input_tokens_details") or {}).get("cached_tokens",0) for u in billed),
        "reasoning_output_tokens":sum((u.get("output_tokens_details") or {}).get("reasoning_tokens",0) for u in billed),
        "cache_write_input_tokens":sum((u.get("input_tokens_details") or {}).get("cache_write_tokens",0) for u in billed)}
    if (base/"terminal-wire").is_dir():report["terminal_channels"]=terminal_index(base/"terminal-wire")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    print(json.dumps(audit(p.parse_args().directory),indent=2))
