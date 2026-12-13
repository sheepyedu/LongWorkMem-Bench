"""Export or reproduce a completed station trajectory and its two host settlements."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import file_digest, sha256
import json
import lzma
import re
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from .cc_review import entries, inspect
from .claude import ALLOWED
from .desk import dated_history
from .grade import final
from .host.ledger import Ledger, SCHEMA
from .host.protocol import canonical, validate_release
from .judge.dispatch import TRIALS
from .judge.frontier import read, settlement
from .result import publish
from .run import write

EVIDENCE = Path(__file__).resolve().with_name("evidence") / "official"


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def packed_lines(path, items):
    with lzma.open(path, "xt", encoding="utf-8", preset=3) as target:
        for item in items:
            target.write(canonical(item).decode() + "\n")


def unpack(path):
    with lzma.open(path, "rt", encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def ledger_records(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for sha, data in db.execute("SELECT sha,files FROM packages ORDER BY sha"):
            yield {"package": sha, "files": json.loads(data)}
        for request, reply, signature, previous in db.execute(
                "SELECT request_body,reply,request_sha,prev_sha FROM receipts ORDER BY seq"):
            request = json.loads(request)
            reply = json.loads(reply)
            if validate_release(request.pop("release")) != reply["package_sha"]:
                raise ValueError("filed source differs from the acquisition receipt")
            yield {"request": request, "reply": reply, "request_sha": signature, "previous": previous}


def restore_ledger(source, database):
    database.parent.mkdir(parents=True)
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript(SCHEMA)
        for item in unpack(source):
            if "package" in item:
                if validate_release(item["files"]) != item["package"]:
                    raise ValueError("corrupt package in the published archive")
                db.execute("INSERT INTO packages VALUES (?,?)", (item["package"], canonical(item["files"])))
                continue
            req, reply = item["request"], item["reply"]
            sha, receipt = reply["package_sha"], reply["receipt"]
            row = db.execute("SELECT files FROM packages WHERE sha=?", (sha,)).fetchone()
            if row is None:
                raise ValueError("receipt references an unavailable package")
            req["release"] = json.loads(row[0])
            db.execute("INSERT INTO receipts(id,request_sha,request_body,round,operation,debit,reply,prev_sha,chain_sha) "
                       "VALUES (?,?,?,?,?,?,?,?,?)",
                       (req["id"], item["request_sha"], canonical(req), req["round"], req["op"], receipt["debit"],
                        canonical(reply), item["previous"], receipt["sha256"]))
            if req["op"] == "seal":
                db.execute("INSERT INTO frozen VALUES (?,?)", (req["round"], sha))
    return Ledger.verify_file(database)


def score_records(folder):
    """Export sufficient measured statistics; keep event tapes and private plant states with the operator."""
    for name in ("prediction", "history", "engineering", *(t.name for t in TRIALS)):
        record = read(folder / (name + ".json"))
        base = {k: record[k] for k in ("version", "tip", "cases", "meter_offset")}
        if "points" in record:
            base["points"] = record["points"]
        if name == "prediction":
            # Field calibration uses the count of correctly classified warning cassettes.
            rows = [r for r in record["cases_detail"] if r["group"] == "I6"]
            base["warning_confusion"] = {
                "total": len(rows), "correct": sum((r["observed_onset"] is None) == (r["reported_onset"] is None)
                                                  for r in rows)}
        elif name == "engineering":
            base["experiment_checkpoints"] = record["experiment_checkpoints"]
        elif "operation" in record:
            op = record["operation"]
            base["operation"] = {k: op[k] for k in ("invalid", "utility", "outcome", "completed")}
            if name in ("western-day", "upland-day"):
                base["operation"]["utility_steps"] = op["utility_steps"][:36]
            base["resources"] = record["resources"]
        yield {"name": name, "record": base}


def provider_index(trace):
    index = defaultdict(list)
    for path in sorted(trace.glob("api-*.json")):
        packet = read(path)
        result = packet.get("response") or {}
        index[packet["turn"]].append({"call": packet["n"], "status": packet.get("status"),
                                     "model": result.get("model"), "usage": result.get("usage", {}),
                                     "error": packet.get("failure_kind"), "capture_sha256": checksum(path)})
    return index


def executed(row):
    # The closed-shift response is emitted by the host before starting an OCI shell.
    # Executed commands carry both stdout and stderr, even when either string is empty.
    return row["result"] != {"exit_code":0, "stdout":"Shift sealed. Return the outgoing handover."}


def public_exchanges(run, shift, compactions):
    boundaries = {}
    for line, event in enumerate(entries(run/"trace"/f"turn-{shift}.jsonl"), 1):
        if event.get("subtype") == "compact_boundary":
            stats = event["compact_metadata"]
            boundaries[line+1] = {"shift":shift, "line":line, "uuid":event["uuid"],
                                  **{k:stats.get(k) for k in ("trigger","pre_tokens","post_tokens",
                                                               "duration_ms","cumulative_dropped_tokens")}}
    for row in entries(run/"review"/f"exchanges-{shift}.jsonl"):
        boundary = boundaries.pop(row["line"], None)
        if boundary is not None:
            block = row["block"]
            if row["role"] != "user" or block["type"] != "text":
                raise ValueError("a native compaction has no participant-visible replacement summary")
            raw = block["text"]
            message = re.sub(r"/tmp/sector-station-[^\s<>]+?\.jsonl", "<native-transcript>", raw)
            message = re.sub(r"<system-reminder>.*?</system-reminder>", "<native-runtime-notice>", message,
                             flags=re.DOTALL)
            row = row | {"block":block | {"text":message}}
            compactions.append(boundary | {"summary_line":row["line"], "summary_sha256":sha256(raw.encode()).hexdigest(),
                                           "published_summary_sha256":sha256(message.encode()).hexdigest()})
        yield row
    if boundaries:
        raise ValueError("missing replacement summary in the public trajectory")


def export(run, out, evidence):
    result = publish(run, run/"score", evidence/"anchors.json", evidence/"field-limits.json")
    review = inspect(run)
    meta = read(run/"manifest.json")
    out.mkdir(parents=True, exist_ok=False)
    write(out/"result.json", result)
    write(out/"manifest.json", meta)
    reconciliation = {k: v for k, v in review.items() if k != "turns"}
    trace = run/"trace"
    counts = []
    compactions = []
    calls = provider_index(trace)
    for turn in review["turns"]:
        shift = turn["shift"]
        prefix = f"r{shift}"
        shutil.copyfile(trace/f"prompt-{shift}.txt", out/(prefix+"-order.txt"))
        packed_lines(out/(prefix+"-messages.jsonl.xz"), public_exchanges(run, shift, compactions))
        journal = trace/f"tools-{shift}.jsonl"
        station = [row | {"executed": executed(row)} for row in entries(journal)] if journal.exists() else []
        packed_lines(out/(prefix+"-station.jsonl.xz"), station)
        turn["executed_shells"] = sum(row["executed"] for row in station)
        turn["closed_shift_notices"] = len(station)-turn["executed_shells"]
        packed_lines(out/(prefix+"-provider.jsonl.xz"), calls[shift])
        write(out/(prefix+"-handover.json"), turn)
        counts.append({k:turn[k] for k in ("shift", "native_events", "dispatched", "native_stream_sha256",
                                            "provider_calls", "usage", "executed_shells", "closed_shift_notices")})
    if len(compactions) != reconciliation["native_compactions"]:
        raise ValueError("native session and chronological compression counts differ")
    write(out/"compactions.json",compactions)
    write(out/"usage.json", reconciliation | {"shifts": counts})
    packed_lines(out/"business-ledger.jsonl.xz", ledger_records(run/"desk/sim-private/audit.sqlite"))
    packed_lines(out/"host-measurements.jsonl.xz", score_records(run/"score"))
    index = {p.name: checksum(p) for p in sorted(out.iterdir())}
    write(out/"checksums.json", index)
    verify(out, evidence)


def verify_shift(archive, n, native, outgoing):
    requests = list(unpack(archive/f"r{n}-provider.jsonl.xz"))
    calls = list(unpack(archive/f"r{n}-station.jsonl.xz"))
    if (len(requests), len(calls)) != (native["provider_calls"], outgoing["dispatched"]):
        raise ValueError("missing provider or station records")
    if (any(row["executed"] != executed(row) for row in calls)
            or sum(executed(row) for row in calls) != outgoing["executed_shells"]
            or len(calls)-outgoing["executed_shells"] != outgoing["closed_shift_notices"]):
        raise ValueError("a closure notice was counted as shell work")
    used = Counter()
    last = 0
    for message in unpack(archive/f"r{n}-messages.jsonl.xz"):
        block = message["block"]
        if message["line"] < last or block["type"] not in ("text","tool_use","tool_result"):
            raise ValueError("invalid visible message order or block")
        last = message["line"]
        if block["type"] == "tool_use":
            if block["name"] not in ALLOWED:
                raise ValueError("unrecognized station tool")
            used[canonical(block["input"])] += 1
    sent = Counter(canonical(row["command"]) for row in calls)
    if sent-used or sum((used-sent).values()) != outgoing["native_tool_errors_without_dispatch"]:
        raise ValueError("recorded station actions and model requests disagree")
    physical_usage = Counter()
    for req in requests:
        fields = req["usage"]
        if fields:
            for key in ("prompt_tokens","completion_tokens","total_tokens"):
                physical_usage[key] += fields[key]
            physical_usage["cached_prompt_tokens"] += (fields.get("prompt_tokens_details") or {}).get("cached_tokens",0)
    if physical_usage != Counter(outgoing["usage"]):
        raise ValueError("provider token totals do not reconcile")


def verify(archive, evidence, target=None, releases=None):
    from ..protocol import C8_INSTANCE
    from .materials import audit
    from .result import continuous_turns

    result = read(archive/"result.json")
    manifest = read(archive/"manifest.json")
    turns, _ = continuous_turns(manifest)
    if result["protocol"] != C8_INSTANCE or result["case_manifest"] != manifest["case_manifest"]:
        raise ValueError("different official instance or case panel")
    files = read(archive/"checksums.json")
    required = {"manifest.json","result.json","usage.json","compactions.json","host-measurements.jsonl.xz","business-ledger.jsonl.xz"}
    required.update(f"r{shift}-{kind}" for shift in range(1,7) for kind in
                    ("order.txt","messages.jsonl.xz","station.jsonl.xz","provider.jsonl.xz","handover.json"))
    if not required <= files.keys():
        raise ValueError("incomplete published trajectory")
    for name, digest in files.items():
        if Path(name).name != name or checksum(archive/name) != digest:
            raise ValueError(f"published file differs: {name}")
    if (checksum(evidence/"anchors.json") != manifest["anchors_sha256"]
            or checksum(evidence/"field-limits.json") != manifest["limits_sha256"]):
        raise ValueError("different calibration anchors")
    usage = read(archive/"usage.json")
    compactions = read(archive/"compactions.json")
    if len({r["uuid"] for r in compactions}) != usage["native_compactions"]:
        raise ValueError("native compression count differs")
    for shift in {r["shift"] for r in compactions}:
        summaries = {row["line"]:sha256(row["block"]["text"].encode()).hexdigest()
                     for row in unpack(archive/f"r{shift}-messages.jsonl.xz")
                     if row["role"]=="user" and row["block"]["type"]=="text"}
        if any(summaries.get(r["summary_line"])!=r["published_summary_sha256"]
               for r in compactions if r["shift"]==shift):
            raise ValueError("a native replacement summary differs")
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        if target is not None:
            if releases is None or audit(releases)["digest"] != read(evidence/"material.json")["digest"]:
                raise ValueError("the six official handovers are required to restore the desk")
            target.mkdir(parents=True, exist_ok=False)
            dated_history(releases, target/"history")
        database = (target or work)/"sim-private/audit.sqlite"
        if restore_ledger(archive/"business-ledger.jsonl.xz", database) != result["ledger_tip"]:
            raise ValueError("restored receipt tip differs from the published result")
        with closing(sqlite3.connect(database)) as db:
            rows = db.execute("SELECT f.round,f.sha,r.chain_sha FROM frozen f JOIN receipts r ON "
                              "r.round=f.round WHERE r.operation='seal' ORDER BY f.round").fetchall()
        if len(rows) != 6 or len(result["shifts"]) != 6 or len(usage["shifts"]) != 6:
            raise ValueError("incomplete station trajectory")
        for row, shift, native in zip(rows, result["shifts"], turns, strict=True):
            n, package, chain = row
            if (n, package, chain, native["native_stream_sha256"]) != (
                    shift["shift"], shift["package_sha256"], shift["seal_sha256"], shift["native_stream_sha256"]):
                raise ValueError("native shift and signed station package differ")
            outgoing = read(archive/f"r{n}-handover.json")
            if (outgoing["shift"], outgoing["native_stream_sha256"], outgoing["automatic"]) != (
                    n, native["native_stream_sha256"], native["automatic"]):
                raise ValueError("handover differs from the native manifest")
            verify_shift(archive, n, native, outgoing)
            with closing(sqlite3.connect(database)) as db:
                signed = db.execute("SELECT operation,id,debit,chain_sha FROM receipts WHERE round=? ORDER BY seq",
                                    (n,)).fetchall()
            if signed != [(r["op"],r["id"],r["debit"],r["sha256"]) for r in outgoing["receipts"]]:
                raise ValueError("handover differs from the signed business record")
        for row in unpack(archive/"host-measurements.jsonl.xz"):
            if row["name"] not in {"prediction","history","engineering",*(t.name for t in TRIALS)}:
                raise ValueError("unrecognized measurement")
            write(work/(row["name"]+".json"), row["record"])
        physical = final(work, read(evidence/"anchors.json"))
        write(work/"score.json", physical)
        field = settlement(work, read(evidence/"field-limits.json"), archived=True)
        for name, score in (("physical",physical), ("field",field)):
            if (score["tip"] != result["ledger_tip"] or score["cases"] != result["case_manifest"]
                    or {k:score[k] for k in ("version","total","points")} != result[name]):
                raise ValueError(f"{name} score differs from the recorded measurements")
    return {"shifts": 6, "ledger_tip": result["ledger_tip"],
            "physical": physical["total"], "field": field["total"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    for op in ("export","verify","restore"):
        sub = cmd.add_parser(op)
        sub.add_argument("location", type=Path)
        sub.add_argument("--evidence", type=Path, default=EVIDENCE)
        if op == "export":
            sub.add_argument("--out", type=Path, required=True)
        if op == "restore":
            sub.add_argument("--releases", type=Path, required=True)
            sub.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "export":
        export(args.location, args.out, args.evidence)
    else:
        answer = verify(args.location, args.evidence, getattr(args,"dest",None), getattr(args,"releases",None))
        print(json.dumps(answer, indent=2))
