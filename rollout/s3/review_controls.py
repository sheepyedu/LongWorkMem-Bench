"""Verify every stored action and grade in the public-interface control batch."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json

from tasks.s3.replay import grade, replay
from tasks.s3.rules import wire
from tasks.s3.scenario import Case


def inspect(job):
    root,rating=job
    case=Case(rating["seed"],rating["variant"])
    folder=root/f"{case.seed}-{case.variant}"
    calls=Counter()
    rejects=Counter()
    def observe(_,event,response):
        if event["type"]=="call":
            calls[event["tool"]]+=1
            if response.get("error"):
                rejects[event["tool"]]+=1
    transcript=folder/f'{rating["policy"]}.jsonl'
    desk=replay(transcript,folder/"bastion_codex.sqlite",case,observe=observe)
    outcome=grade(desk)
    if any(outcome[k]!=rating[k] for k in ("physical","windows","score","subscores","ledger_sha256")):
        raise ValueError(f"Control record differs for {transcript}")
    if outcome["receipt_root"]!=rating["journal_root"]:
        raise ValueError(f"Control root differs for {transcript}")
    return {"policy":rating["policy"],"seed":case.seed,"variant":case.variant,
            "score":outcome["score"],"call_counts":dict(calls),"rejections":dict(rejects),
            "receipt_root":outcome["receipt_root"]}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("calibration",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--jobs",type=int,default=8)
    a=parser.parse_args()
    ratings=json.loads((a.calibration/"calibration.json").read_bytes())
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        results=list(pool.map(inspect,((a.calibration,r) for r in ratings)))
    total=sum(sum(r["call_counts"].values()) for r in results)
    reject=sum(sum(r["rejections"].values()) for r in results)
    a.output.write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")
    print(wire({"campaigns":len(results),"public_calls_reviewed":total,"rejected_calls":reject}).decode())


if __name__=="__main__":
    main()
