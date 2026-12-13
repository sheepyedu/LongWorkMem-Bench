"""Run one English RankLab session and replay its five frozen releases natively."""
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

LAB = Path(__file__).resolve().parent


def operator_script(name, *args):
    subprocess.run([sys.executable, str(LAB / name), *map(str,args)],check=True)


def grade(run, controls, entries, *, run_judge=True):
    if run_judge:
        operator_script("grade.py", entries, run/"grades", "--calibration",controls/"calibration",
                    "--anchor",controls/"anchor","--native-profile",controls,"--replay",31)
    operator_script("agent-run/scores.py",run)
    operator_script("agent-run/recompute.py",run)
    stages = json.loads((run/"audit/scores.json").read_bytes())
    profile = json.loads((controls/"profile.json").read_bytes())
    return dict(total=sum(s["total"] for s in stages), stages=stages, nativeCPU=profile["cpu"],
                architecture=profile["architecture"], replay=31, units=35)


def run(dest, controls, model, url, key):
    from tasks.c7.native_cpu import ready, verified
    if not ready(controls):
        raise ValueError("Validate the C7 reference on the selected CPU before starting a session")
    profile = json.loads((controls/"profile.json").read_bytes())
    if profile.get("dockerScratch"):
        os.environ["RANK_DOCKER_SCRATCH"]=profile["dockerScratch"]
    os.environ.update(RANK_IMAGE=profile["images"]["runtime"],
                      RANK_PARTICIPANT_IMAGE=profile["images"]["participant"])
    verified(controls)
    spec = importlib.util.spec_from_file_location("ranklab_live", LAB/"agent-run/live.py")
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    live.main(dest, model=model, url=url, key=key,
              compact_window=int(os.environ["LWM_AUTO_COMPACT_WINDOW"]))
    manifest=json.loads((dest/"manifest.json").read_bytes())
    if manifest["status"]!="complete" or [s["stage"] for s in manifest["turns"]]!=list(range(1,6)):
        raise ValueError("RankLab requires all five frozen releases")
    for stage in range(1,6):
        operator_script("agent-run/rebuild.py",dest,dest/"entries",stage)
    with (controls/"timing.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return grade(dest,controls,dest/"entries")
