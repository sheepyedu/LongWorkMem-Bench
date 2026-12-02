"""Start a HarborStore practice checkout or seal the current public work order."""
import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import uuid
import json
from pathlib import Path
import shutil

from work_orders import issue
from runstate import freeze
from managed import docker_run, docker_exec

PACKAGE = Path(__file__).resolve().parent


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".pending")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n")
    temp.replace(path)


def start(root):
    root.mkdir(parents=True, exist_ok=False)
    shutil.copytree(PACKAGE/"starter",root/"work")
    write(root/"state.json", {"completed":0})
    advance(root, 1)


def advance(root, number):
    text = (PACKAGE/"orders"/f"{number:02}.txt").read_text().rstrip("\n")
    issue(root, number, text, write, freeze)
    print(root/"work/tickets"/f"{number:02}.txt")


def handover(root):
    state = json.loads((root/"state.json").read_bytes())
    shift = state["completed"]+1
    if shift > 10:
        print("All ten handovers are complete.")
        return
    target = root/"snapshots"/str(shift)
    if not target.exists():
        freeze(root/"work",target)
        # Cargo may hard-link an installed executable to its build cache.
        for name in ("harbor-store", "quay-logfmt"):
            rel = Path("target/release")/name
            src, dest = root/"work"/rel, target/rel
            if src.is_file() and not src.is_symlink() and src.resolve().is_relative_to((root/"work").resolve()) and not dest.exists():
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(src,dest)
    if shift < 10:
        advance(root,shift+1)
    write(root/"state.json",{"completed":shift})
    if shift == 10:
        print("All ten handovers are complete.")


def pressure(root):
    if json.loads((root/"state.json").read_bytes())["completed"] != 7:
        raise ValueError("The public pressure exercise opens during shift 8")
    image = os.environ.get("C6_IMAGE","longworkmem-harbor:linux-1")
    name = "harbor-practice-"+uuid.uuid4().hex
    # The immutable package supplies the workload driver. Only the engine runs
    # in the 64 MiB cgroup and writes to the container's own scratch volume.
    sys.path.insert(0,str(PACKAGE/"starter"))
    from load import measure
    cmd = ["docker","run","--detach","--pull=never","--name",name,"--network","none","--read-only",
           "--cpus","1","--memory","64m","--memory-swap","64m","--pids-limit","128",
           "-v",str((root/"work").resolve())+":/workspace:ro","-v","/perf",
           "--cap-drop","ALL","--security-opt","no-new-privileges","-w","/workspace"]
    try:
        subprocess.run(docker_run(cmd,image,["sleep","infinity"]),check=True,stdout=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory() as tmp:
            wrapper = Path(tmp)/"engine"
            wrapper.write_text("#!/bin/sh\nexec "+shlex.join(
                docker_exec(name,["/workspace/target/release/harbor-store","/perf/store"]))+"\n")
            wrapper.chmod(0o700)
            print(json.dumps(measure(Path(tmp)/"load",20,17217,binary=str(wrapper))))
    finally:
        subprocess.run(["docker","rm","-fv",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("start","handover","pressure"))
    parser.add_argument("attempt",type=Path)
    args=parser.parse_args()
    {"start":start,"handover":handover,"pressure":pressure}[args.action](args.attempt.resolve())
