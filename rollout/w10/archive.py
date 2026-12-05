"""Export public W10 traces and independently replay their signed office events."""

import argparse
import gzip
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from tasks.w10.audit import json_lines
from tasks.w10.contracts import wire
from tasks.w10.corpus import Corpus
from tasks.w10.gateway import PRIVATE_PATTERN, SECRET_PATTERN
from tasks.w10.score import grade
from tasks.w10.session import replay
from tasks.w10.sources import sha256

ADDITIONAL_SECRETS = re.compile(rb"omnitax-local-[a-f0-9]{40}|(?:gh[pousr]_|github_pat_|AIza)[A-Za-z0-9_-]{20,}")
GATE_FIELDS = ("id","window","time","route","status","upstream","provider_model","duration_s",
               "completed_response","terminal_type","error","request_sha256")
TOKEN_FIELDS = ("input_tokens","output_tokens","prompt_tokens","completion_tokens","total_tokens",
                "input_tokens_details","output_tokens_details","prompt_tokens_details","completion_tokens_details")


def jsonl(path):
    for number,row in json_lines(path):
        if not row:
            raise ValueError(f"Invalid JSON event on line {number} in {path.name}")
        yield number,row


def public_native(path):
    for number,row in jsonl(path):
        kind = row.get("type")
        if kind in {"stream_event","rate_limit_event"}:
            continue
        if kind=="system" and row.get("subtype") in {"thinking_tokens","ui_invalidate"}:
            continue
        if kind in {"assistant","user"}:
            message = row.get("message") or {}
            parts = message.get("content")
            if isinstance(parts,list):
                allowed = {"text","tool_use","tool_result"}
                visible = [part for part in parts if isinstance(part,dict) and part.get("type") in allowed]
                if not visible:
                    continue
                row = dict(row,message=dict(message,content=visible))
        if kind in {"item.started","item.updated","item.completed"}:
            if row.get("item",{}).get("type") in {"reasoning","encrypted_reasoning"}:
                continue
        yield {"file":path.name,"line":number,"event":row}


def public_metering(source):
    for _,event in jsonl(source):
        usage = event.get("usage",{})
        row = {key:event[key] for key in GATE_FIELDS if key in event}
        row["usage"] = {key:usage[key] for key in TOKEN_FIELDS if key in usage}
        yield row


def encode_rows(rows):
    return b"".join(wire(row)+b"\n" for row in rows)


def checked_blob(name, blob):
    if SECRET_PATTERN.search(blob) or ADDITIONAL_SECRETS.search(blob) or PRIVATE_PATTERN.search(blob):
        raise ValueError(f"Protected material in public trace stream {name}")
    return blob


def export(source, audit_file, output):
    audit = json.loads(audit_file.read_bytes())
    sealed = json.loads((source/"completed.json").read_bytes())
    evaluation = sealed["evaluation"]
    if not audit["match_replay"] or audit["score_as_run"]!=evaluation or audit["profile"]["boundary_findings"]:
        raise ValueError("Run requires a clean exact replay before archiving")
    desk = source/"desk/desk.jsonl"
    head = next(jsonl(desk))[1]
    streams = {
        "desk.jsonl.gz":desk.read_bytes(),
        "client.jsonl.gz":(source/"client.jsonl").read_bytes(),
        "provider.jsonl.gz":encode_rows(public_metering(source/"gateway.jsonl")),
        "transcript.jsonl.gz":encode_rows(event for path in sorted((source/"native").glob("*.jsonl"))
                                          for event in public_native(path)),
    }
    runtime = audit["run"]
    manifest = {
        "format":"omnitax-public-trace/1","material":head["material"],"office":head["office"],
        "scoring":evaluation["edition"],"score":evaluation["score"],"rounds":sealed["rounds"],
        "evaluation_sha256":sha256(wire(evaluation)),
        "runtime":{key:runtime[key] for key in ("family","model","reasoning","client_version","context_window",
                                              "compact_at","started_at")},
        "profile":{key:audit["profile"][key] for key in ("totals","by_round","models_observed",
                                                       "native_compactions","transport_issues")},
        "duration_seconds":audit["duration_seconds"],"files":{},
    }
    reviewed = audit["score"]
    if reviewed["edition"]!=evaluation["edition"]:
        manifest["review"] = {"scoring":reviewed["edition"],"score":reviewed["score"],
                              "evaluation_sha256":sha256(wire(reviewed))}
    files = {}
    for name,blob in streams.items():
        files[name] = packed = gzip.compress(checked_blob(name,blob),compresslevel=9,mtime=0)
        manifest["files"][name] = {"sha256":sha256(packed),"uncompressed_sha256":sha256(blob),
                                  "lines":blob.count(b"\n")}
    output.mkdir(parents=True)
    for name,blob in files.items():
        (output/name).write_bytes(blob)
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")


def verify(corpus, archive):
    info = json.loads((archive/"manifest.json").read_bytes())
    if info["material"]!=corpus.material:
        raise ValueError("Build the frozen material named in the archive manifest")
    with TemporaryDirectory(prefix="omnitax-public-",dir=Path.cwd()) as temp:
        journal = Path(temp)/"desk.jsonl"
        for name,item in info["files"].items():
            if name not in {"desk.jsonl.gz","client.jsonl.gz","provider.jsonl.gz","transcript.jsonl.gz"}:
                raise ValueError("Unknown trace stream")
            packed = (archive/name).read_bytes()
            blob = checked_blob(name,gzip.decompress(packed))
            if (sha256(packed)!=item["sha256"] or sha256(blob)!=item["uncompressed_sha256"]
                    or blob.count(b"\n")!=item["lines"]):
                raise ValueError(f"Trace stream digest mismatch for {name}")
            if name=="desk.jsonl.gz":
                journal.write_bytes(blob)
        office = replay(corpus,journal,Path(temp)/"office")
        result = grade(office,info["scoring"])
        if (office.office!=info["office"] or sha256(wire(result))!=info["evaluation_sha256"]
                or result["score"]!=info["score"] or result["windows_committed"]!=info["rounds"]):
            raise ValueError("Published score does not match the signed office events")
        summary = {"score":result["score"],"rounds":result["windows_committed"],"edition":result["edition"]}
        if review := info.get("review"):
            checked = grade(office,review["scoring"])
            if sha256(wire(checked))!=review["evaluation_sha256"] or checked["score"]!=review["score"]:
                raise ValueError("Published reviewed score does not match the signed office events")
            summary["reviewed_score"] = checked["score"]
            summary["reviewed_edition"] = checked["edition"]
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation",required=True)
    for operation,fields in (("export",("source","audit_file","archive")),("verify",("corpus","archive"))):
        command = commands.add_parser(operation)
        for field in fields:
            command.add_argument(field,type=Path)
    args = parser.parse_args()
    if args.operation=="export":
        export(args.source,args.audit_file,args.archive)
    else:
        print(json.dumps(verify(Corpus.load(args.corpus,verify=True),args.archive),sort_keys=True))


if __name__=="__main__":
    main()
