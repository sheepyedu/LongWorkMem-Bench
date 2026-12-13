"""Build and invoke the isolated, stateless rehearsal database role."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from tasks.c13.vendor import DIRECTORY
from tasks.c13.workstation import release
from .rootfs import prepare
from .runtime import bundle


def build(base, image, wheel):
    with ZipFile(wheel) as z:
        metadata, = [n for n in z.namelist() if n.endswith(".dist-info/METADATA")]
        if b"\nVersion: 1.1.3\n" not in z.read(metadata):
            raise ValueError("DuckDB 1.1.3 wheel required")
    prepare(base,image,databases=True)
    out = Path(image)/"opt/c13-sidecar"
    out.mkdir()
    with ZipFile(wheel) as z:
        z.extractall(out)
    for name,data in release(1).items():
        if name.startswith("sqlglot_baseline/sqlglot/") or name=="sqlglot_baseline/c13_sqlglot.py":
            dest=out/name.removeprefix("sqlglot_baseline/")
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
    package = out/"sidecar"
    package.mkdir()
    (package/"__init__.py").touch()
    for name in ("database.py","preview_worker.py"):
        shutil.copy(DIRECTORY/"host"/name,package)


def run(runtime,image,target,sql):
    # Keep DuckDB's process-wide initialization within the address-space budget
    # on hosts with many CPUs. Individual queries already use one engine thread.
    cpu = str(min(os.sched_getaffinity(0)))
    command = ["taskset","--cpu-list",cpu,"python3","-m","sidecar.preview_worker"]
    try:
        with bundle(runtime,image,"sidecar",command,{},
                    address_limit=2<<30,clean=False) as cmd:
            p = subprocess.run(cmd,input=json.dumps({"target":target,"sql":sql}),capture_output=True,
                               text=True,timeout=12,check=True)
        result = json.loads(p.stdout)
        if not isinstance(result,dict) or "ok" not in result:
            raise ValueError("Invalid rehearsal result")
        return result
    except subprocess.TimeoutExpired:
        return {"ok":False,"error":"Rehearsal query exceeded its time window"}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path)
    p.add_argument("image",type=Path)
    p.add_argument("wheel",type=Path)
    a=p.parse_args()
    build(a.base,a.image,a.wheel)
