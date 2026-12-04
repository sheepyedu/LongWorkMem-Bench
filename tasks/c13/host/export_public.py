"""Export a reviewed native session and its sealed deliveries for publication."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory

from .desk import canonical, final_receipt, restore
from .evidence_ledger import file_hash, read
from .trace_audit import SECRET, responses


EXTRA_CREDENTIALS = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{35,}|"
    r"xox[baprs]-[A-Za-z0-9-]{26,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b"
    r"|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"
)
TOOL_CALLS = {"custom_tool_call", "function_call"}
TOOL_OUTPUTS = {"custom_tool_call_output", "function_call_output"}


def checked_bytes(data):
    text = data.decode("utf-8", "replace")
    if SECRET.search(text) or EXTRA_CREDENTIALS.search(text):
        raise ValueError("Credential candidate in shareable material")
    return data


def save_gzip(path, data):
    path.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))


def request_index(run, audit):
    origins = {}
    requests = []
    for item in audit["requests"]:
        idx = item["index"]
        exchange = run / "requests" / f"{idx:06d}"
        metadata = read(exchange / "exchange.json")
        wire, events = responses(exchange / "response.raw.gz",
                                 interrupted=bool(metadata.get("transport_error")))
        if sha256(wire).hexdigest() != item["response_sha256"]:
            raise ValueError(f"Provider response hash mismatch at request {idx}")
        for event in events:
            action = event.get("item") or {}
            if event["type"] == "response.output_item.done" and action.get("type") in TOOL_CALLS:
                origins.setdefault(action["call_id"], idx)
        requests.append({k: item[k] for k in ("index", "stage", "status", "visible_files",
                         "visible_sha256", "request_sha256", "response_sha256")})
    return origins, requests


def visible_text(parts):
    if isinstance(parts, str):
        return parts
    if any(part["type"] not in {"output_text", "input_text", "text"} for part in parts):
        raise ValueError("Unexpected structured participant content")
    return [part["text"] for part in parts]


def participant_events(run, origins):
    session, = (run / "sessions").rglob("*.jsonl")
    events = []
    for number, raw in enumerate(session.read_bytes().splitlines(), 1):
        record = json.loads(raw)
        row = {"session_line": number, "timestamp": record["timestamp"]}
        if record["type"] == "compacted":
            events.append({**row, "event": "compaction"})
        if record["type"] != "response_item":
            continue
        data = record["payload"]
        kind = data["type"]
        if kind == "message" and data["role"] in {"user", "assistant"}:
            events.append({**row, "event": "message", "role": data["role"],
                           "text": visible_text(data["content"])})
        if kind in TOOL_CALLS | TOOL_OUTPUTS:
            call_id = data["call_id"]
            row.update(call_id=call_id, request=origins[call_id])
            if kind in TOOL_CALLS:
                row.update(event="tool_call", tool=data["name"],
                           arguments=data.get("input", data.get("arguments")))
            else:
                row.update(event="tool_result", output=visible_text(data["output"]))
            events.append(row)
    return events, matched_calls(events)


def matched_calls(events):
    called = Counter(row["call_id"] for row in events if row["event"] == "tool_call")
    returned = Counter(row["call_id"] for row in events if row["event"] == "tool_result")
    if called != returned:
        raise ValueError("Unmatched calls or results in the native transcript")
    return sum(called.values())


def claude_events(run):
    session, = (run / "sessions").rglob("*.jsonl")
    events = []
    for number, raw in enumerate(session.read_bytes().splitlines(), 1):
        record = json.loads(raw)
        role = record["type"]
        if role not in {"user", "assistant"}:
            continue
        row = {"session_line":number, "timestamp":record["timestamp"]}
        content = record["message"]["content"]
        if isinstance(content, str):
            content = [{"type":"text", "text":content}]
        for part in content:
            kind = part["type"]
            if kind == "text":
                events.append({**row, "event":"message", "role":role, "text":part["text"]})
            elif kind == "tool_use":
                events.append({**row, "event":"tool_call", "call_id":part["id"], "tool":part["name"],
                               "arguments":part["input"]})
            elif kind == "tool_result":
                events.append({**row, "event":"tool_result", "call_id":part["tool_use_id"],
                               "output":visible_text(part.get("content","")), "error":part.get("is_error",False)})
            elif kind not in {"thinking","redacted_thinking"}:
                raise ValueError("Unexpected structured Claude Code content")
    return events, matched_calls(events)


def claude_requests(run,audit):
    traces = sorted((run / "trace").glob("api-*.json"))
    if len(traces) != len(audit["requests"]):
        raise ValueError("Incomplete Claude Code exchange archive")
    requests = []
    for path,row in zip(traces,audit["requests"]):
        exchange = read(path)
        if exchange["n"] != row["index"] or exchange.get("status") != row["status"]:
            raise ValueError("Claude Code exchange differs from the reviewed ledger")
        requests.append({**row, "exchange_sha256":file_hash(path)})
    return requests


def snapshot(db, dest, sid, stage, phase, valid):
    with TemporaryDirectory(prefix="c13-public-snapshot-") as tmp:
        tree = Path(tmp) / "source"
        restore(db, sid, tree)
        archive = io.BytesIO()
        inventory = {}
        with tarfile.open(fileobj=archive, mode="w") as tar:
            for path in sorted(p for p in tree.rglob("*") if p.is_file()):
                name = path.relative_to(tree).as_posix()
                data = checked_bytes(path.read_bytes())
                info = tarfile.TarInfo(name)
                info.mode = 0o644
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
                inventory[name] = sha256(data).hexdigest()
        seal = sha256(canonical(inventory).encode()).hexdigest()
        if sid != f"c13-r{stage}-{phase}-{seal}":
            raise ValueError("Sealed submission and exported source differ")
        target = dest / f"R{stage}-{phase}-{seal[:12]}.tar.gz"
        save_gzip(target, archive.getvalue())
        return {"submission_id": sid, "stage": f"R{stage}", "phase": phase, "manifest_valid": bool(valid),
                "files": len(inventory), "file": target.name, "file_sha256": file_hash(target)}


def export(run, audit_path, review, dest, *, grade_paths=None):
    result = read(run / "result.json")
    audit = read(audit_path)
    if (result["fixture"] or audit["fixture"] or audit["integrity_findings"] or audit["review_flags"]
            or result["fixture_findings"] or (review is not None and read(review / "review-flags.json"))):
        raise ValueError("The native run still needs a private exposure review")
    client = "claude" if "claude" in result else "codex"
    if client == "codex" and review is None:
        raise ValueError("Codex publication requires the private line review")
    db = run / "intake.sqlite"
    receipt = final_receipt(db)
    if not receipt or receipt != result["receipt"] or receipt != result.get("host_receipt",receipt):
        raise ValueError("The final receipt differs from the sealed intake")
    if client == "claude":
        requests = claude_requests(run,audit)
        events, tool_calls = claude_events(run)
    else:
        origins, requests = request_index(run, audit)
        events, tool_calls = participant_events(run, origins)
    stream = checked_bytes(b"".join(canonical(row).encode()+b"\n" for row in events))
    dest.mkdir(parents=True, exist_ok=False)
    transcript = dest / "transcript.jsonl.gz"
    save_gzip(transcript, stream)
    snapshots = [snapshot(db, dest, *record) for record in result["submissions"]]
    grades = {}
    grade_paths = grade_paths or {name:run/name for name in ("grade-original","grade-replay")}
    for name,path in grade_paths.items():
        score = read(path / "score.json")
        observations = read(path / "observations.json")
        compliance = read(path / "compliance.json")
        grades[name] = {"score": score, "observations": observations, "compliance": compliance}
    grade_path = dest / "observations.json.gz"
    save_gzip(grade_path, checked_bytes(canonical(grades).encode()+b"\n"))
    manifest = {k: result[k] for k in ("model", "reasoning_effort",client,"mode", "feedback_mode",
                                       "elapsed_seconds", "returncode")}
    manifest.update({k: result[k] for k in ("material", "interface") if k in result})
    manifest.update(receipt=receipt, requests=requests, events=len(events), tool_calls=tool_calls,
                    tool_results=tool_calls, compactions=audit.get("compactions",0), usage=audit.get("provider_usage"),
                    scores={name:grade["score"]["total_score"] for name,grade in grades.items()},
                    snapshots=snapshots, transcript_sha256=file_hash(transcript),
                    observations_sha256=file_hash(grade_path))
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "audit", "review", "destination"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--grade",action="append",default=[],metavar="VERSION=PATH",
                        help="Replayed score directory. Can be repeated; defaults to the as-run pair.")
    args = parser.parse_args()
    paths={}
    for value in args.grade:
        name,sep,path=value.partition("=")
        if not sep or not name or not path or name in paths:
            parser.error("--grade requires a unique VERSION=PATH")
        paths[name]=Path(path)
    export(args.run, args.audit, None if args.review==Path("-") else args.review, args.destination,
           grade_paths=paths)
