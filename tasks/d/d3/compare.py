"""Compare W06 outcomes for one matched long/prefix pair."""

import argparse
import csv
import json
from pathlib import Path

from tasks.creation import desk


def score_window(run, manifest):
    with (run/"checks.csv").open(newline="",encoding="utf-8") as stream:
        rows = {row["check_id"]: row for row in csv.DictReader(stream) if row["window"]=="W06"}
    stage = next(row for row in manifest["blocks"] if row["window"]=="W06")
    if manifest["status"] != "complete" or any(r["status"] not in ("pass","fail") for r in rows.values()):
        raise ValueError("W06 must be sealed and scored")
    if sum(float(r["weight"]) for r in rows.values())!=24:
        raise ValueError("W06 report needs the complete 24-point rubric")
    integrity=desk.read(run/"audit.json")["integrity"]
    if integrity["faults"] or integrity.get("private_marker_requests"):
        raise ValueError("The audited record has an integrity fault")
    return stage, {key:dict(earned=float(r["awarded"]),evidence=json.loads(r["actual"]))
                   for key,r in rows.items()}


def compare(long_run, short_run):
    long, short = [desk.load(run,"d3") for run in (long_run,short_run)]
    desk.verify(long_run,long)
    desk.verify(short_run,short)
    if long["mode"]!="progressive" or short["targets"]!=[6] or short["mode"]!="isolated-turn":
        raise ValueError("Compare the progressive run with its isolated W06")
    if short["image"]!=long["image"] or any(long["runtime"].get(key)!=short["runtime"].get(key)
                for key in ("harness","provider","model","effort","git_revision")) or any(
                long["config"].get(k)!=short["config"].get(k) for k in ("backend","case","control")) or (
                bool(long["config"].get("images"))!=bool(short["config"].get("images"))):
        raise ValueError("The two runs must use the same model, harness and execution configuration")
    originals={r["index"]:r for r in long["blocks"] if r["index"]<=5}
    if len(originals)!=5 or len(short["prefix"])!=5 or any(
        r["snapshot_tree_hash"]!=originals[r["index"]]["snapshot_tree_hash"]
        or r["prompt_hash"]!=originals[r["index"]]["prompt_hash"] for r in short["prefix"]
    ):
        raise ValueError("The isolated turn must start from this long run's sealed W05")
    with (long_run/"checks.csv").open(newline="",encoding="utf-8") as stream:
        if not any(r["window"]=="W05" and r["check_id"]=="D11-RETAIN-COMMISSION" and r["status"]=="pass"
                   for r in csv.DictReader(stream)):
            raise ValueError("W05 must pass the signed commissioning contract for a matched memory comparison")
    _, left=score_window(long_run,long)
    _, right=score_window(short_run,short)
    a,b=[sum(r["earned"] for r in x.values()) for x in (left,right)]
    return {"max":24,"long_W06":a,"short_W06":b,"memory_drop":b-a,"checks":{"long":left,"short":right}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("long",type=Path)
    parser.add_argument("short",type=Path)
    args=parser.parse_args()
    print(json.dumps(compare(args.long.resolve(),args.short.resolve()),indent=2))
