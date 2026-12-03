"""Build the C3-only exact-value control and measure the million-entry DAG in the clean verifier."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from .intake import store
from .rebuild import rebuild
from tasks.c12.upstream import ROOT


def run(runtime, image, agent, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    src=Path(__file__).parent/"baselines/compact-dag"
    manifest=json.loads((ROOT/"materials/R1/bench_harness/manifest.example.json").read_bytes())
    manifest.update(language_standard="C11", migrated_modules=["core","matrices"])
    files=[(str(p.relative_to(src)),p.read_bytes()) for p in sorted(src.rglob("*"))
           if p.is_file() and "__pycache__" not in p.parts]
    db=output/"intake.db"
    receipt=store(db,"R5","final",[*files,("manifest.json",json.dumps(manifest).encode())])
    sid=receipt["submission_id"]
    build=output/"build"
    report=rebuild(runtime,image,db,sid,build)
    if not report["build_ok"] or report["L3"]:
        raise ValueError("Clean C3 control rebuild failed")
    (output/"build.json").write_text(json.dumps(report))
    subprocess.run([sys.executable,"-m","tasks.c12.host.efficiency_oci",runtime,image,agent,
                    db,sid,build,output/"build.json",output/"measurement","--groups","C3",
                    "--seed","482103"],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for name in ("verifier","agent","output"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    run(a.runtime,a.verifier,a.agent,a.output)
