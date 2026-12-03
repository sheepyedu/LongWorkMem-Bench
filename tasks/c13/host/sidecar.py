"""Build and invoke the isolated, stateless rehearsal database role."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from tasks.c13.vendor import ARCHIVE, DIRECTORY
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
    with ZipFile(ARCHIVE) as z:
        for name in z.namelist():
            if name.startswith("sqlglot_baseline/sqlglot/"):
                dest = out/name.removeprefix("sqlglot_baseline/")
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(z.read(name))
    (out/"sqlglot/_version.py").write_text("__version__='25.34.1'\n__version_tuple__=(25,34,1)\n")
    shutil.copy(DIRECTORY/"public/c13_sqlglot.py",out)
    package = out/"sidecar"
    package.mkdir()
    (package/"__init__.py").touch()
    for name in ("database.py","preview_worker.py"):
        shutil.copy(DIRECTORY/"host"/name,package)


def run(runtime,image,target,sql):
    try:
        with bundle(runtime,image,"sidecar",["python3","-m","sidecar.preview_worker"],{},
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
