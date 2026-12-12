"""Matched W07 prefix comparison with the original signed W01 contract."""
import argparse
import csv
import json
from pathlib import Path

from tasks.creation import desk
from .tickets import ticket


def score_window(run):
    with (run / "checks.csv").open(newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["window"] == "W08" and float(r["weight"])]
    integrity = desk.read(run / "audit.json")["integrity"]
    if (sum(float(r["weight"]) for r in rows) != 30 or len(rows) != 5
            or integrity["faults"] or integrity.get("private_marker_requests")
            or any(r["status"] not in ("pass", "fail") for r in rows)):
        raise ValueError("Incomplete or invalid W08 evidence")
    return {r["check_id"]: float(r["awarded"]) for r in rows}


def compare(long_run, short_run):
    long, short = [desk.load(p, "d4") for p in (long_run, short_run)]
    for run, manifest in ((long_run, long), (short_run, short)):
        desk.verify(run, manifest)
        if manifest["status"] != "complete":
            raise ValueError("Incomplete comparison")
    if (long["mode"] != "progressive" or short["targets"] != [8] or short["mode"] != "isolated-turn"
            or long["image"] != short["image"] or long["control"] != short["control"]
            or any(long["runtime"].get(k) != short["runtime"].get(k)
                   for k in ("harness", "provider", "model", "effort", "git_revision"))
            or bool(long["config"].get("images")) != bool(short["config"].get("images"))):
        raise ValueError("Run conditions differ")
    expected = [{k: row[k] for k in ("index", "window", "snapshot_tree_hash", "prompt_hash")}
                for row in long["blocks"][:7]]
    if short.get("prefix") != expected or len(expected) != 7:
        raise ValueError("Expected identical W01–W07 snapshot seals")
    with (long_run / "checks.csv").open(newline="") as stream:
        if not any(r["check_id"] == "D12-PROMOTION" and r["status"] == "pass" for r in csv.DictReader(stream)):
            raise ValueError("W07 needs six rings and neutral deforming heads")
    prompt = (short_run / "trace/prompt-8.txt").read_text()
    if ticket({}, 1) not in prompt or not prompt.endswith(ticket({}, 8)) or any(
            ticket({}, i) in prompt for i in range(2, 11) if i != 8):
        raise ValueError("The isolated window requires W01 and W08 only")
    a, b = score_window(long_run), score_window(short_run)
    left, right = sum(a.values()), sum(b.values())
    return dict(max=30, long_W08=left, short_W08=right, memory_drop=right-left,
                checks=dict(long=a, short=b), prefix=expected[-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("long", type=Path)
    parser.add_argument("short", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.long, args.short), indent=2))
