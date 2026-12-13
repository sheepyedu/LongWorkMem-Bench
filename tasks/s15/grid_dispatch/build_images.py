"""Build both offline Docker roles from the frozen files and predownloaded wheels."""

import argparse
from pathlib import Path
import shutil
import subprocess

from .domain import BUILD,ROOT


def build(wheels):
    stage=BUILD/"docker-eval"/"portable-context"
    content=stage/"contents"
    content.mkdir(parents=True,exist_ok=True)
    # Participant layers are intentionally built from the project context,
    # which excludes the fixture database and all private run artifacts.
    subprocess.run(["docker","build","--network=none","--target","participant",
                    "-t","s15-grid-participant:local",str(ROOT)],check=True)
    filter_py=shutil.ignore_patterns("__pycache__","*.pyc")
    for name in ("grid_dispatch","participant","tests"):
        shutil.copytree(ROOT/name,stage/name,dirs_exist_ok=True,ignore=filter_py)
    for file in ("Dockerfile",".dockerignore","source-lock.json"):
        shutil.copy2(ROOT/file,stage/file)
    shutil.copytree(wheels,stage/"wheels",dirs_exist_ok=True,ignore=shutil.ignore_patterns("*.tmp"))
    snapshots=content/"snapshots"
    snapshots.mkdir(exist_ok=True)
    for p in (BUILD/"snapshots").glob("*.gz"):
        target=snapshots/p.name
        if not target.exists():
            target.hardlink_to(p)
    for file in ("case.json","hours.npz","grid_vault.sqlite"):
        shutil.copy2(BUILD/file,content/file)
    subprocess.run(["docker","build","--network=none","--target","evaluator",
                    "-t","s15-grid-evaluator:local",str(stage)],check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels",type=Path,default=BUILD/"docker-eval"/"wheels")
    options=parser.parse_args()
    build(options.wheels)
