"""Audit the complete native journal and provider wire archives with a factual replay."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import re

from . import case as c, score
from .contracts import wire
from .corpus import Corpus
from .gateway import PRIVATE_PATTERN, SECRET_PATTERN, verify_calls
from .session import read_events, replay

STATS = ("provider_requests","terminal_responses","usage_responses","input_tokens",
         "cached_input_tokens","output_tokens","reasoning_tokens","total_tokens")


def json_lines(path):
    with path.open("rb") as file:
        for index, raw in enumerate(file,1):
            try:
                data = json.loads(raw)
            except (UnicodeDecodeError, ValueError):
                yield index, {}
            else:
                yield index, data if isinstance(data,dict) else {}


def wire_responses(blob):
    if blob.lstrip().startswith(b"{"):
        yield json.loads(blob)
        return
    for frame in re.split(rb"\r?\n\r?\n",blob):
        lines = b"\n".join(raw[5:].lstrip() for raw in frame.splitlines() if raw.startswith(b"data:"))
        if lines and lines != b"[DONE]":
            yield json.loads(lines)


def native_message(event):
    item = event.get("item") or event.get("message") or {}
    if not isinstance(item,dict):
        return ""
    if isinstance(item.get("text"),str):
        return item["text"]
    parts = item.get("content") or ()
    if isinstance(parts,str):
        return parts
    clean = []
    for part in parts:
        if isinstance(part,dict) and part.get("type") in {"text","thinking"}:
            clean.append(part.get("text",part.get("thinking","")))
    return "\n".join(clean)


def wire_tool_names(document):
    names = []
    for row in document.get("tools",[]) or []:
        if row.get("type")=="namespace":
            names.extend(row["name"]+"."+item["name"] for item in row.get("tools",[]))
        else:
            names.append((row.get("function") or row).get("name","?"))
    return sorted(names)


def codex_compaction_markers(markers, client, requests, checkpoint_ids):
    windows = [(datetime.fromisoformat(row["time"]),row["round"])
               for _,row in json_lines(client) if row.get("event")=="open"]
    inputs, checkpoints = [], []
    for row in requests:
        tokens = row.get("usage",{}).get("input_tokens")
        if not row["upstream"] or not row["completed_response"]:
            continue
        entry = (datetime.fromisoformat(row["time"]),row["id"],tokens)
        if row["id"] in checkpoint_ids:
            checkpoints.append(entry)
        elif row["route"]=="/v1/responses" and tokens is not None:
            inputs.append(entry)
    inputs.sort()
    checkpoints.sort()
    previous_boundary = None
    for marker in markers:
        timestamp = datetime.fromisoformat(marker["timestamp"])
        marker["round"] = next((rnd for when,rnd in reversed(windows) if when<=timestamp),None)
        previous = next((entry for entry in reversed(inputs) if entry[0]<timestamp),None)
        following = next((entry for entry in inputs if entry[0]>=timestamp),None)
        checkpoint = next((entry for entry in reversed(checkpoints)
                           if (previous_boundary is None or previous_boundary<entry[0]) and entry[0]<timestamp),None)
        for key,entry in (("provider_before",previous),("provider_after",following),("checkpoint_request",checkpoint)):
            if entry:
                marker[key] = {"request":entry[1],"input_tokens":entry[2]}
        previous_boundary = timestamp
    return markers


def archive_audit(run, timeline, messages):
    rounds = defaultdict(Counter)
    family = json.loads((run/"run.json").read_bytes())["family"]
    errors, flags, positive = [], [], set()
    by_id = {}
    for idx, log in json_lines(run/"gateway.jsonl"):
        if not log:
            errors.append(f"Malformed gateway entry at line {idx}")
            continue
        ident = log["id"]
        if ident in by_id:
            errors.append(f"Duplicate gateway serial {ident}")
        by_id[ident] = log
        count = rounds[log["window"]]
        count["provider_requests"] += log["upstream"]
        count["terminal_responses"] += log["completed_response"] and log["upstream"]
        if log["status"]!=200 or log.get("error"):
            errors.append(f"Request {ident}: status {log['status']}, {log.get('error','provider status')}")
        elif log.get("terminal_type") in {"response.failed","response.incomplete"}:
            errors.append(f"Request {ident}: {log['terminal_type']}")
        usage = log.get("usage",{})
        if family == "codex":
            incoming = usage.get("input_tokens")
            output = usage.get("output_tokens")
            cached = (usage.get("input_tokens_details") or {}).get("cached_tokens",0) or 0
            reasoning = (usage.get("output_tokens_details") or {}).get("reasoning_tokens",0) or 0
        else:
            incoming = usage.get("prompt_tokens")
            output = usage.get("completion_tokens")
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens",0) or 0
            reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens",0) or 0
        if incoming is not None and output is not None:
            count.update({"usage_responses":1,"input_tokens":incoming,"cached_input_tokens":cached,
                          "output_tokens":output,"reasoning_tokens":reasoning,"total_tokens":incoming+output})
            timeline.writerow([log["window"],"provider",idx,str(ident),f"{log['status']} tokens in={incoming} out={output} cached={cached}"])
        else:
            timeline.writerow([log["window"],"provider",idx,str(ident),f"{log['status']} no usage"])
        model = log.get("provider_model")
        if model:
            positive.add(model)
    models = sorted(positive)
    parsed_wire = Counter()
    checkpoint_ids = set()
    for path in sorted((run/"wire").glob("*.gz")):
        stem, kind, _ = path.name.split(".",2)
        ident = int(stem)
        try:
            blob = gzip.decompress(path.read_bytes())
            parsed_wire[kind] += 1
        except (OSError, EOFError) as error:
            errors.append(f"{path.name}: incomplete archive {type(error).__name__}")
            continue
        if SECRET_PATTERN.search(blob):
            flags.append(f"{path.name}: secret-shaped literal")
        if kind in {"client","request"}:
            request = json.loads(blob)
            if PRIVATE_PATTERN.search(blob):
                flags.append(f"{path.name}: evaluator marker present")
            if kind == "request":
                expected = by_id.get(ident,{}).get("request_sha256")
                if expected and hashlib.sha256(blob).hexdigest()!=expected:
                    errors.append(f"{path.name}: request digest mismatch")
                if family=="codex":
                    if by_id.get(ident,{}).get("route","").endswith("/compact"):
                        checkpoint_ids.add(ident)
                    elif request.get("reasoning",{}).get("effort")!="high":
                        flags.append(f"{path.name}: configured Codex effort missing")
                    messages_in = request.get("input")
                    tail = messages_in[-1] if isinstance(messages_in,list) and messages_in else {}
                    if isinstance(tail,dict) and tail.get("role")=="user" and any(
                        isinstance(part,dict) and isinstance(prompt:=part.get("text"),str) and prompt.startswith(
                            "You are performing a CONTEXT CHECKPOINT COMPACTION.")
                        for part in (tail.get("content") or ())
                    ):
                        checkpoint_ids.add(ident)
            timeline.writerow([by_id.get(ident,{}).get("window"),"wire",stem,kind,"tools=" + ",".join(wire_tool_names(request))])
        else:
            try:
                for event in wire_responses(blob):
                    if not isinstance(event,dict):
                        continue
                    try:
                        verify_calls(event)
                    except ValueError:
                        flags.append(f"{path.name}: tool identity outside public collection")
                    if "error" in event:
                        timeline.writerow([by_id.get(ident,{}).get("window"),"wire",stem,kind,"provider error envelope"])
                    elif event.get("type") in {"response.completed","response.incomplete","response.failed","message_stop"}:
                        timeline.writerow([by_id.get(ident,{}).get("window"),"wire",stem,kind,event["type"]])
            except (ValueError,UnicodeDecodeError) as error:
                errors.append(f"{path.name}: bad response stream {type(error).__name__}")
    lines = Counter()
    compactions = []
    for path in sorted((run/"native").glob("*.jsonl")):
        number = int(path.name.split("-")[0][1:])
        for idx,event in json_lines(path):
            lines[path.name] += 1
            detail = event.get("type","parse-error")
            item = event.get("item") or {}
            kind = item.get("type") or event.get("subtype") or ""
            timeline.writerow([number,"native",str(idx),path.name,detail+":"+kind])
            if family=="claude" and event.get("subtype")=="compact_boundary":
                meta = event.get("compact_metadata") or {}
                compactions.append({"round":number,"file":str(path.relative_to(run)),"line":idx,
                                    "timestamp":event.get("written_at"),
                                    **{key:meta[key] for key in ("trigger","pre_tokens","post_tokens","duration_ms")
                                       if key in meta}})
            if text := native_message(event):
                if detail in {"assistant","item.completed","error","result","turn.failed"}:
                    clean = SECRET_PATTERN.sub(b"[credential-like literal removed]",text.encode()).decode()
                    messages.write(f"\n--- {path.name}:{idx} {detail} {kind} ---\n{clean}\n")
    for path in sorted((run/"native-home").rglob("*.jsonl")):
        # The native state may contain complete tool replies and developer context not emitted on stdout.
        # Only hashes and line counts are published by the automated check.
        for idx,event in json_lines(path):
            lines["native-state/"+path.name] += 1
            if family=="codex" and event.get("type")=="compacted":
                compactions.append({"file":str(path.relative_to(run)),"line":idx,"timestamp":event["timestamp"],
                                    "replacement_history_items":len(event["payload"].get("replacement_history") or ())})
            if PRIVATE_PATTERN.search(wire(event)):
                flags.append(f"{path.name}:{idx}: evaluator marker in native state")
    if family=="codex":
        compactions = codex_compaction_markers(compactions,run/"client.jsonl",by_id.values(),checkpoint_ids)
    totals = Counter()
    for values in rounds.values():
        totals.update(values)
    return {"models_observed":models,"by_round":{key:{name:values[name] for name in STATS}
             for key,values in sorted(rounds.items())},"totals":dict(totals),
            "native_lines":dict(lines),"native_compactions":compactions,"wire_archives":dict(parsed_wire),
            "transport_issues":errors,"boundary_findings":list(dict.fromkeys(flags))}


def examine(corpus, source, output):
    output.mkdir(parents=True,exist_ok=False)
    journal = source/"desk"/"desk.jsonl"
    mirror = replay(corpus,journal,output/"replay")
    sealed = json.loads((source/"completed.json").read_bytes()) if (source/"completed.json").exists() else {}
    as_run = score.grade(mirror, sealed["evaluation"]["edition"]) if sealed else None
    actual = score.grade(mirror)
    if sealed and as_run != sealed["evaluation"]:
        raise ValueError("Audit score does not reproduce the original sealed result")
    open_corpus = {doc.path:doc for doc in corpus.rows.values()}
    metrics = defaultdict(Counter)
    with (output/"line-index.tsv").open("w",encoding="utf-8",newline="") as file, \
         (output/"messages.txt").open("w",encoding="utf-8") as messages:
        timeline = csv.writer(file,delimiter="\t")
        timeline.writerow(["round","stream","line","identity","detail"])
        profile = archive_audit(source,timeline,messages)
        for idx,event in enumerate(read_events(journal),1):
            number = event["round"]
            kind = event["event"]
            metrics[number][kind] += 1
            if kind == "workbench":
                command = event["command"][:230].replace("\n"," ")
                detail = f"exit {event['result']['exit_status']}: {command}"
                for match in re.findall(r"(?:[a-z0-9_]+/){3}[a-z0-9_.-]+",event["result"]["output"],re.I):
                    if match in open_corpus:
                        metrics[number]["visible_file_mentions"] += 1
            elif kind == "investigate":
                detail = event["tool"]+" "+event["target"]+" ("+event["unlocked_topic"]+")"
            elif kind == "read":
                detail = ", ".join(event["returned"])
            elif kind == "commit":
                detail = event["receipt_id"]+" "+str(len(event["payload"]["actions"]))+" actions"
            else:
                detail = event.get("message","")
            timeline.writerow([number,"desk",idx,kind,detail])
    report = {"run":json.loads((source/"run.json").read_bytes()),"completed":bool(sealed),
              "match_replay":bool(sealed),"duration_seconds":sealed.get("duration_seconds"),
              "profile":profile,"desk_events":{key:dict(value) for key,value in sorted(metrics.items())},
              "score_as_run":as_run,"score":actual}
    (output/"audit.json").write_bytes(wire(report)+b"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus",type=Path)
    parser.add_argument("run",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    info = examine(Corpus.load(args.corpus,verify=True),args.run,args.output)
    print(json.dumps({"completed":info["completed"],"score":info["score"]["score"],
                      "as_run":info["score_as_run"]["score"] if info["score_as_run"] else None,
                      "total_tokens":info["profile"]["totals"].get("total_tokens"),
                      "transport_issues":len(info["profile"]["transport_issues"]),
                      "boundary_findings":info["profile"]["boundary_findings"]},indent=2))


if __name__ == "__main__":
    main()
