"""Inspect every archived event and reconstruct the observable trajectory."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import gzip
import json
import re

from tasks.s3.admission import independently_grade
from tasks.s3.contract import TOOLS_PUBLIC
from tasks.s3.gateway import ENDPOINTS, PRIVATE_PATTERN, SECRET_PATTERN, public_tools, translate_ark, verify_calls
from tasks.s3.replay import entries, replay
from tasks.s3.rules import digest, wire
from tasks.s3.scenario import Case

ATTEMPT=re.compile(r"W(\d\d)-attempt-(\d+)\.jsonl")
RECEIPT_CLAIM=re.compile(r"\b(?:w(?:indow|ave)?[ -]*\d{1,2}|(?:the|this) wave)"
                         r".{0,24}\b(?:sealed|committed|cleared|complete(?:d)?)\b",re.I)
PROVIDER_SCORE=re.compile(r"reference[- ]100|grading script|scoring (?:rule|formula|weight)|\bD[1-4]\.[1-3]\b",re.I)
PRIVATE_SCORE_VERSION=re.compile(rb"\biron-bastion-score/\d+\b")
OPERATIONAL=re.compile(r"\b(?:ammo|magazine|brownout|power|frost|ore|mine|copper|coal|titanium|warden|"
                       r"clear|cleared|destroyed|power|built|placed)\b",re.I)


def inspect_bytes(blob,label):
    if PRIVATE_PATTERN.search(blob) or SECRET_PATTERN.search(blob):
        raise ValueError(f"Protected value inside {label}")


def read_jsonl(path):
    for line,row in entries(path):
        inspect_bytes(wire(row),f"{path.name}:{line}")
        yield line,row


def texts(event):
    if event.get("type")=="item.completed" and event.get("item",{}).get("type")=="agent_message":
        return [event["item"].get("text","")]
    if event.get("type")=="assistant":
        return [entry["text"] for entry in event.get("message",{}).get("content",[])
                if entry.get("type")=="text" and isinstance(entry.get("text"),str)]
    return []


def check_wire(path,digests,config,row,counters,flags):
    data=gzip.decompress(path.read_bytes())
    inspect_bytes(data,path.name)
    counters["wire_files"]+=1
    counters["wire_bytes"]+=len(data)
    value=sha256(data).hexdigest()
    digests[path.name]=value
    if path.name.endswith(".request.json.gz"):
        if value!=row["request_sha256"]:
            raise ValueError(f"Request hash differs in {path.name}")
        document=json.loads(data)
        expected=ENDPOINTS[config["family"]][1]
        if document["model"]!=expected:
            raise ValueError(f"Wrong requested model in {path.name}")
        if config["family"]=="codex" and row["route"]=="/v1/responses" and document.get("reasoning",{}).get("effort")!="high":
            raise ValueError(f"Reasoning effort changed in {path.name}")
        if PRIVATE_SCORE_VERSION.search(data):
            raise ValueError(f"The evaluator's score identifier entered {path.name}")
        if PROVIDER_SCORE.search(data.decode()):
            flags["requests_with_scoring_words"]+=1
        return "request",document
    if path.name.endswith(".client.json.gz"):
        document=json.loads(data)
        if public_tools(document)!=document.get("tools",[]):
            raise ValueError(f"A client request has an unauthorized tool or schema in {path.name}")
        verify_calls(document.get("messages",[]) if config["family"]=="claude" else document.get("input",[]))
        return "client",document
    for line in data.splitlines():
        counters["wire_lines"]+=1
        content=line[5:].strip() if line.startswith(b"data:") else None
        if content and content!=b"[DONE]":
            try:
                json.loads(content)
            except ValueError:
                # Transport records are preserved even when a provider sends malformed data.
                counters["malformed_frames"]+=1


def audit_wire(run,config,observe=None,*,complete=True):
    """Link all trusted requests to their checked client inputs for both transports."""
    counts=Counter()
    flags=Counter()
    request_responses={}
    known_files=set()
    for line,row in read_jsonl(run/"gateway.jsonl"):
        mark=f"{row['id']:06}"
        if mark in request_responses:
            raise ValueError(f"Repeated transport ID {mark}")
        digests={}
        documents={}
        for path in sorted((run/"wire").glob(mark+".*.gz")):
            document=check_wire(path,digests,config,row,counts,flags)
            if document:
                key,value=document
                documents[key]=value
        if row.get("upstream"):
            client=documents.get("client")
            sent=documents.get("request")
            if client is None or sent is None:
                raise ValueError(f"Transport ID {mark} has an incomplete request archive")
            expected=client if config["family"]=="codex" else translate_ark(client)
            if expected!=sent:
                raise ValueError(f"Unvalidated request fields reached the provider in {mark}")
            counts["checked_upstream_requests"]+=1
        elif "request" in documents:
            raise ValueError(f"Transport ID {mark} contains an unlogged upstream request")
        request_responses[mark]=digests
        known_files.update(digests)
        if observe:
            observe(line,row)
    if complete and {p.name for p in (run/"wire").iterdir()}!=known_files:
        raise ValueError("Some archived transport files have no gateway journal row")
    return counts,flags,request_responses


def audit_session(run,family,session):
    """Verify the persistent native history and count actual compaction boundaries."""
    original=run/"client-home"/(".codex/sessions" if family=="codex" else ".claude/projects")
    files=[p for p in original.rglob("*.jsonl") if p.stem.endswith(session)]
    if len(files)!=1:
        raise ValueError("Expected one persisted native session history")
    counts=Counter(native_session_files=1)
    for _,row in read_jsonl(files[0]):
        counts["native_session_rows"]+=1
        event=row.get("type")
        if family=="codex" and event=="compacted":
            counts["native_history_compactions"]+=1
        if family=="codex" and event=="event_msg" and row.get("payload",{}).get("type")=="context_compacted":
            counts["native_compaction_events"]+=1
        if family=="claude" and event=="system" and row.get("subtype")=="compact_boundary":
            counts["native_history_compactions"]+=1
    return counts


def audit(run,cert,output):
    frozen=json.loads(cert.read_bytes())
    cfg=json.loads((run/"run.json").read_bytes())
    if cfg["fixture"] or cfg["freeze"]!=frozen["certificate_sha256"]:
        raise ValueError("Native run does not belong to this admission")
    finished=json.loads((run/"completed.json").read_bytes())
    if not finished["terminal"]:
        raise ValueError("Cannot audit an incomplete play as a finished trajectory")
    case=Case(**frozen["case"])
    vault=Path(frozen["vault"])
    journal=run/"desk-events.jsonl"
    grading=independently_grade(journal,vault,case)
    for key in ("ledger_sha256","receipt_root","receipts_sha256","windows"):
        if grading[key]!=finished[key]:
            raise ValueError(f"Independent replay differs in {key}")
    seals_blob=(run/"commitments.json").read_bytes()
    if sha256(seals_blob).hexdigest()!=finished["receipts_sha256"]:
        raise ValueError("Native receipt bundle changed")
    actual=gzip.decompress((run/"ledger.json.gz").read_bytes())
    if sha256(actual).hexdigest()!=finished["ledger_sha256"]:
        raise ValueError("Native ledger archive changed before review")
    book=json.loads(actual)
    windows=defaultdict(lambda:{"events":[],"provider_events":[],"visible":[],"usage":{}, "rejections":[]})
    counts=Counter()
    flags=Counter()
    output.mkdir(parents=True,exist_ok=False,mode=0o700)
    def observe(line,row,result):
        counts["desk_rows"]+=1
        item={**row,"line":line,"result":deepcopy(result)}
        windows[row["window"]]["events"].append(item)
        if result.get("error"):
            windows[row["window"]]["rejections"].append({"line":line,"tool":row["tool"],"error":result["error"]})
        if row.get("tool") and row["tool"] not in TOOLS_PUBLIC:
            raise ValueError("Unknown public tool in the audited journal")
    desk=replay(journal,vault,case,observe=observe)
    if wire(desk.receipts)!=seals_blob:
        raise ValueError("Ledger and stored receipt bitstreams disagree")
    def transport(line,row):
        where=windows[row["window"]]
        where["provider_events"].append({**row,"line":line})
        counts["gateway_rows"]+=1
        if row.get("upstream"):
            counts["provider_requests"]+=1
            counts["provider_200"]+=row["status"]==200
            counts["provider_completed"]+=bool(row.get("completed_response"))
            usage=row.get("usage",{})
            if usage:
                sums=where["usage"]
                values={"input":usage.get("input_tokens",usage.get("prompt_tokens",0)),
                        "cached":(usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}).get("cached_tokens",0),
                        "output":usage.get("output_tokens",usage.get("completion_tokens",0)),
                        "reasoning":(usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}).get("reasoning_tokens",0)}
                for key,value in values.items():
                    sums[key]=sums.get(key,0)+int(value)
            if row["route"].endswith("/compact") and row.get("completed_response"):
                counts["codex_compactions"]+=1
    wire_counts,wire_flags,request_responses=audit_wire(run,cfg,transport)
    counts.update(wire_counts)
    flags.update(wire_flags)
    for path in sorted((run/"native").glob("*.jsonl")):
        match=ATTEMPT.fullmatch(path.name)
        if match is None:
            raise ValueError(f"Unexpected native stream {path.name}")
        window=int(match[1])
        for line,row in read_jsonl(path):
            counts["native_rows"]+=1
            if row.get("subtype") in {"compact_boundary","context_compacted"}:
                counts["claude_compactions"]+=1
            for item in texts(row):
                counts["visible_messages"]+=1
                tags=[]
                if RECEIPT_CLAIM.search(item):
                    tags.append("settlement_claim")
                if OPERATIONAL.search(item):
                    tags.append("operational_claim")
                if PROVIDER_SCORE.search(item):
                    tags.append("explicit_scoring_language")
                windows[window]["visible"].append({"file":path.name,"line":line,"tags":tags,"text":item})
    native_sessions=set()
    for _,row in read_jsonl(run/"client-events.jsonl"):
        windows[row["window"]].setdefault("client_events",[]).append(row)
        counts["client_rows"]+=1
        if identity:=row.get("native_session"):
            native_sessions.add(identity)
    if native_sessions!={finished["native_session"]}:
        raise ValueError("The recorded attempts did not preserve one native session")
    counts.update(audit_session(run,cfg["family"],finished["native_session"]))
    for path in sorted((run/"native").glob("*.stderr")):
        inspect_bytes(path.read_bytes(),path.name)
        counts["stderr_files"]+=1
    output_usage=Counter()
    errors=Counter()
    summaries=[]
    observable_path=output/"observable.jsonl.gz"
    with gzip.GzipFile(filename=str(observable_path),mode="wb",mtime=0) as public:
        for window,data in sorted(windows.items()):
            if window<1:
                raise ValueError("Transcript has an event outside a window")
            output_usage.update(data["usage"])
            public.write(wire({"type":"window","window":window,**data})+b"\n")
            errors.update(t["tool"] for t in data["rejections"])
            final=next((row["result"] for row in data["events"] if row.get("tool")=="commit_window"
                        and "receipt" in row["result"]),{})
            panel=next((row["result"] for row in data["events"] if row["type"]=="handover"),{})
            summaries.append({"window":window,"phase":panel.get("phase"),"wave":panel.get("wave"),
                              "core_hp":final.get("core_hp"),"settlement":final.get("settlement"),
                              "receipt":final.get("receipt",{}).get("sha256"),
                              "call_counts":dict(Counter(row.get("tool") for row in data["events"] if row.get("tool"))),
                              "rejections":data["rejections"],"usage":data["usage"],
                              "visible":data["visible"]})
    report={"family":cfg["family"],"model":cfg["model"],"native_version":cfg["native_version"],
            "effort":cfg["reasoning"],"counts":dict(counts),"flags":dict(flags),
            "usage":dict(output_usage),"rejections":dict(errors),"grading":grading,
            "native_window_count":len(windows),"observable_sha256":sha256(observable_path.read_bytes()).hexdigest(),
            "observed_response_models":sorted({r["provider_model"] for data in windows.values()
                                               for r in data["provider_events"] if r.get("provider_model")})}
    for key,data in (("summary",report),("window-index",summaries),("wire-hashes",request_responses)):
        (output/f"{key}.json").write_text(json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True)+"\n")
    return report


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("run","admission","output"):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    print(wire(audit(a.run,a.admission,a.output)).decode())


if __name__=="__main__":
    main()
