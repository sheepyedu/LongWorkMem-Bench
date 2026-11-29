"""Replay static releases in isolated Chromium. Keep each attempt's evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from . import scenario as s

WEIGHTS = dict(game=28, frontend=24, historical=28, editor=12, maintenance=8)
COUNTS = (3,3,4,1,2,3,2,4,3)


def fingerprint(root):
    h = hashlib.sha256()
    for file in sorted(root.rglob("*")):
        if file.is_symlink():
            body = os.readlink(file).encode()
        elif file.is_file():
            body = file.read_bytes()
        else:
            continue
        h.update(str(file.relative_to(root)).encode()+b"\0"+hashlib.sha256(body).digest())
    return h.hexdigest()


def grade(run, out):
    manifest=json.loads((run/"manifest.json").read_text())
    if manifest["protocol"]!=s.VERSION or manifest["status"]!="complete" or [v["turn"] for v in manifest["turns"]]!=list(range(1,10)):
        raise ValueError("A matching complete nine-release manifest is required")
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    groups=dict.fromkeys(WEIGHTS,0)
    available=dict.fromkeys(WEIGHTS,0)
    receipts=[]
    for t,count in enumerate(COUNTS,1):
        tree=(run/"snapshots"/str(t)).resolve(strict=True)
        args=["docker","run","--rm","--network","none","--read-only","--cap-drop","ALL",
              "--security-opt","no-new-privileges","--memory","900m","--pids-limit","160",
              "--user",f"{os.getuid()}:{os.getgid()}","--tmpfs","/tmp:rw,nosuid,nodev,size=256m",
              "-e","HOME=/tmp","-v",f"{tree}:/site:ro","-v",f"{s.HERE/'inspect.cjs'}:/author/inspect.cjs:ro",
              "-v",f"{out}:/proof:rw",manifest["image"],"node","/author/inspect.cjs","/site","/proof",str(t)]
        proc=subprocess.run(args,capture_output=True,text=True,timeout=180)
        (out/f"driver-{t}.stderr").write_text(proc.stderr)
        if proc.returncode:
            raise RuntimeError(f"Browser driver failure, release {t}: {proc.stderr[-600:]}")
        atoms=json.loads((out/f"round-{t}.json").read_text())
        if len(atoms)!=count or len({a["id"] for a in atoms})!=count:
            raise ValueError("Incomplete case collection")
        for a in atoms:
            groups[a["group"]]+=a["points"]
            available[a["group"]]+=a["max"]
        receipts.append(dict(turn=t,source=fingerprint(tree),points=sum(a["points"] for a in atoms)))
    if available!=WEIGHTS:
        raise ValueError("Score contract mismatch")
    result=dict(version=s.VERSION,points=sum(groups.values()),groups=groups,maxima=available,receipts=receipts)
    s.write(out/"score.json",result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    print(json.dumps(grade(a.run.resolve(),a.out.resolve()),indent=2))

