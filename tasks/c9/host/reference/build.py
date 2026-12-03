"""Build a named control in a fresh context. Only patched service code enters the image."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
from ..cluster import Cluster
from ..runtime_images import author_bases
from ..timing_slot import background
from . import opening, governance, backlog, incident, compatibility, batching

ROOT=Path(__file__).resolve().parents[2]


@background()
def build(image, skip, bulk=False, optimized=False, *, strategy=None, stage=None):
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        for name in ["Dockerfile",".dockerignore"]:
            shutil.copy(ROOT/name,tmp/name)
        shutil.copytree(ROOT/"participant",tmp/"participant",ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT/"host/partner",tmp/"host/partner")
        shutil.copytree(ROOT/"host/observation",tmp/"host/observation")
        shutil.copytree(ROOT/"desk",tmp/"desk")
        if strategy is not None:
            from .variants import apply
            if stage not in range(1,6):raise ValueError("control requires a release stage")
            apply(tmp/"participant",stage,strategy)
        else:
            opening.apply(tmp/"participant",skip)
            governance.apply(tmp/"participant",skip)
            backlog.apply(tmp/"participant",skip)
            incident.apply(tmp/"participant",skip)
            compatibility.apply(tmp/"participant",skip)
            if bulk:batching.apply(tmp/"participant")
            if optimized:
                from .frontier import apply as optimize
                optimize(tmp/"participant")
        cl=Cluster()
        cl.docker("build","--network","none",*author_bases(),"--target","service","-t",image,str(tmp))
        identifier=cl.docker("image","inspect","--format","{{.Id}}",image).stdout.strip()
        print(identifier,flush=True)
        return identifier


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("image");parser.add_argument("--omit",action="append",default=[])
    parser.add_argument("--bulk",action="store_true")
    parser.add_argument("--frontier",action="store_true")
    args=parser.parse_args()
    build(args.image,args.omit,args.bulk or args.frontier,args.frontier)
