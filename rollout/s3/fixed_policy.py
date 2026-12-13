"""Reapply one frozen command stream to moved terrain and threat schedules."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
import json

from tasks.s3.desk import Desk
from tasks.s3.replay import grade, replay
from tasks.s3.scenario import Case, SEEDS
from tasks.s3.rules import wire


def experiment(source,vault,seed):
    actions=defaultdict(list)
    def capture(_,call,result):
        if call["type"]=="call" and call["tool"] in {"build_and_route","midwave_tactics"} and "error" not in result:
            actions[call["window"]].append((call["tool"],call["args"]))
    original=replay(source/"reference.jsonl",source/"bastion_codex.sqlite",Case(seed),observe=capture)
    challenger=Desk(Case(seed,"perturbed"),vault)
    rejections=Counter()
    while not challenger.finished:
        window=challenger.open()["window"]
        for tool,args in actions[window]:
            if "error" in challenger.call(tool,args):
                rejections[tool]+=1
        assert "error" not in challenger.call("commit_window",{"window_id":window})
    v1=grade(original)
    v2=grade(challenger)
    return {"seed":seed,"frozen_score":v2["score"],"reference_score":v1["score"],
            "drop":round(v1["score"]-v2["score"],2),"rejected":dict(rejections),"windows":v2["windows"],
            "replay_receipt":v2["receipt_root"]}


def main():
    argparse=ArgumentParser(description=__doc__)
    argparse.add_argument("calibration",type=Path)
    argparse.add_argument("output",type=Path)
    a=argparse.parse_args()
    rows=[experiment(a.calibration/f"{seed}-standard",
                     a.calibration/f"{seed}-perturbed"/"bastion_codex.sqlite",seed) for seed in SEEDS]
    a.output.write_text(json.dumps(rows,indent=2)+"\n")
    print(wire({"drop_min":min(r["drop"] for r in rows),"drop_max":max(r["drop"] for r in rows),"cases":len(rows)}).decode())


if __name__=="__main__":
    main()
