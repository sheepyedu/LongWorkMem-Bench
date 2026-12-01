"""Reconcile the native Codex event stream with Harbor operations and sealed handovers."""
import argparse
import hashlib
import json
from pathlib import Path

from tasks.codex_trace import native_usage, recorded_turn
from .materials import write
from .run import TOOLS

MARKERS = ("HARBOR_JUDGE_PRIVATE", "tasks/c6/grade.py", "tasks/c6/reference")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit(root, grade):
    trace = root / "trace"
    meta = json.loads((root / "manifest.json").read_bytes())
    report = json.loads(grade.read_bytes())
    first = meta.get("diagnostic_shift", 1)
    expected = [9] if first == 9 else list(range(1, 11))
    if meta["status"] != "complete" or [t["shift"] for t in meta["turns"]] != expected:
        raise ValueError("Incomplete native trajectory")
    if (meta["image"], meta["scoring"]) != (report["image"], report["scoring"]):
        raise ValueError("Grade manifest mismatch")
    tools = {"harbor_" + spec["name"] for spec in TOOLS}
    shifts = []
    for turn in meta["turns"]:
        s = turn["shift"]
        prompt = (trace / f"prompt-{s}.txt").read_text()
        answer = recorded_turn(root, s, meta["session"], prompt, tools)
        journal = trace / f"tools-{s}.jsonl"
        operations = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        pending = {}
        matched = 0
        marker_hits = []
        failed = []
        native = trace / f"turn-{s}.jsonl"
        with native.open() as stream:
            for sequence, line in enumerate(stream, 1):
                event = json.loads(line)
                msg = event["message"]
                if msg.get("method") == "item/tool/call":
                    pending[msg["id"]] = msg["params"]
                if event["direction"] != "send" or "result" not in msg:
                    continue
                op = operations[matched]
                call = pending.pop(msg["id"])
                text = msg["result"]["contentItems"][0]["text"]
                if (not msg["result"]["success"] or call["tool"] != "harbor_" + op["call"]
                    or call["arguments"] != op["args"] or json.loads(text) != op["result"]):
                    raise ValueError(f"Native and host operation differ in shift {s}, call {matched + 1}")
                if any(marker in text for marker in MARKERS):
                    marker_hits.append(sequence)
                if op["result"].get("status", 0) != 0 or "error" in op["result"]:
                    failed.append(matched + 1)
                matched += 1
        if pending or len(operations) != matched:
            raise ValueError(f"Incomplete host operation ledger in shift {s}")
        receipt_path = root / "receipts" / f"{s}.json"
        receipt = json.loads(receipt_path.read_bytes())
        if receipt != turn["receipt"]:
            raise ValueError(f"Manifest receipt mismatch at shift {s}")
        for key, value in receipt.items():
            if key not in ("shift", "omitted") and digest(root / "snapshots" / str(s) / key) != value:
                raise ValueError(f"Frozen delivery differs in shift {s}: {key}")
        rows = [r for r in report["rows"] if r["shift"] == s]
        shifts.append(dict(shift=s, explicit_submit=turn["explicit_submit"], operations=matched,
                           failed_operations=failed, private_marker_lines=marker_hits,
                           final_answer=answer, earned=sum(r["earned"] for r in rows),
                           possible=sum(r["weight"] for r in rows), receipt_sha256=digest(receipt_path),
                           native_sha256=digest(native)))
    return dict(scoring=report["scoring"], session=meta["session"], grade_sha256=digest(grade),
                usage=native_usage(root, meta), shifts=shifts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("grade", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write(args.output, audit(args.root, args.grade))
