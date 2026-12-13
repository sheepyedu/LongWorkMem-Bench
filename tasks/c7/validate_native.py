"""Replay the trusted anchor before admitting a CPU edition to the queue."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from batch import LAB, grade, operator_script
from native_cpu import verified


def validate(controls):
    profile = json.loads((controls/"profile.json").read_bytes())
    os.environ["RANK_IMAGE"] = profile["images"]["runtime"]
    if profile.get("dockerScratch"):
        os.environ["RANK_DOCKER_SCRATCH"]=profile["dockerScratch"]
    verified(controls)
    work = controls/"validation"
    work.mkdir(exist_ok=True)
    card = json.loads((LAB/"judge/scorecard.json").read_bytes())
    with (controls/"timing.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        profile_hash = hashlib.sha256((controls / "profile.json").read_bytes()).hexdigest()
        revision = work / "profile.sha256"
        if revision.exists() and revision.read_text().strip() != profile_hash:
            raise ValueError("Native CPU profile changed. Use a new controls directory.")
        if not revision.exists() and (work / "grades").exists():
            raise ValueError("Unbound validation receipts. Use a new controls directory.")
        revision.write_text(profile_hash)
        for group in ("cases", "contracts"):
            for stage, name, *_ in card[group]:
                receipt = work/"grades"/f"r{stage}-{name}.json"
                if receipt.exists():
                    continue
                for attempt in range(1,4):
                    try:
                        with (work/f"r{stage}-{name}.log").open("a") as log:
                            subprocess.run([sys.executable,str(LAB/"grade.py"),controls/"anchor",work/"grades",
                                "--calibration",controls/"calibration","--anchor",controls/"anchor",
                                "--native-profile",controls,"--replay","31","--stages",str(stage),"--unit",name],
                                stdout=log,stderr=subprocess.STDOUT,check=True)
                    except subprocess.CalledProcessError:
                        if attempt == 3:
                            raise
                    else:
                        break
                print("verified",stage,name,flush=True)
        summary=grade(work,controls,controls/"anchor",run_judge=False)
        if sum(s["capability_pass"] for s in summary["stages"])!=20 or sum(
            s["performance_correct"] for s in summary["stages"])!=15:
            raise ValueError("Positive control failed at least one correctness check")
        summary["profile_sha256"] = profile_hash
        tmp=controls/"validated.tmp"
        tmp.write_text(json.dumps(summary,indent=2))
        tmp.replace(controls/"validated.json")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controls",type=Path)
    validate(parser.parse_args().controls.resolve())
