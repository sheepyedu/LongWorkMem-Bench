"""Recreate the dated publication from the pinned upstream and attributed PR archive."""
import argparse
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
from .upstream_lanes import prepare
from .team.train import build,git
from .team.interactions import augment
from .combine import make
from .starter import create
from .workshop import open_desk
from tasks.flagship.artifacts import rebuild,tree_hash

TASK=Path(__file__).resolve().parents[1]


def produce(cache,target):
    source=cache/"upstream/saleor"
    inventory=json.loads((cache/"inventory.json").read_text())
    target.mkdir(parents=True,exist_ok=False)
    prepare(source,inventory,target/"vendor")
    create(target/"vendor/r1.bundle",cache/"archive",TASK/"public/records",target/"starter.bundle")
    build(target/"starter.bundle",target/"team",augment)
    stages=make(target/"starter.bundle",target/"vendor",target/"team",cache/"prs",target/"combined")
    from .triage import materialize
    materialize(target)
    return package(cache,target,inventory,stages)


def package(cache,target,inventory,stages):
    source=cache/"upstream/saleor"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        desk=Path(tmp)/"work";selected=open_desk(desk,source,inventory,target/"starter.bundle")
        inventory_out=[]
        for s in range(1,6):
            if s>1:
                git(desk,"fetch","--no-tags",str(target/f"combined/r{s}.bundle"),f"refs/heads/released-{s}")
                git(desk,"merge","--no-edit","--no-ff","FETCH_HEAD")
            # Archive the actual published worktree (sparse paths) for the deployed sample.
            source_archive=target/f"deployment-{s}.tar.gz"
            with tarfile.open(source_archive,"w:gz") as tar:
                for entry in sorted(desk.iterdir()):
                    if entry.name!=".git":tar.add(entry,arcname=entry.name)
            digest=rebuild("lwm-chaos:dev",source_archive,target/f"deployed/r{s}","c10")
            files=[p for p in desk.rglob('*') if p.is_file() and '.git' not in p.relative_to(desk).parts]
            inventory_out.append(dict(stage=s,files=len(files),bytes=sum(p.stat().st_size for p in files),
                release=digest,prs=0 if s==1 else stages[s-2]['prs'],
                documents=len(list((desk/f"inbox/r{s}").glob("*"))) if s>1 else len(list((desk/"archive").rglob("*.md")))))
    (target/"assets.json").write_text(json.dumps({"opening_slice":selected,"stages":inventory_out},indent=2)+"\n")
    return inventory_out


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("cache",type=Path);p.add_argument("target",type=Path)
    a=p.parse_args();print(produce(a.cache.resolve(),a.target.resolve()))
