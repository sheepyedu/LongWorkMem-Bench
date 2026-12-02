import argparse
from pathlib import Path
import subprocess
import tempfile
from .workshop import open_desk
from ..host.pg import TestDatabase
import json


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("inventory",type=Path);p.add_argument("starter",type=Path)
    p.add_argument("output",type=Path);p.add_argument("--stage",type=int,default=1,choices=range(1,6));p.add_argument("--selection",default=None);p.add_argument("--include-slow",action="store_true");args=p.parse_args()
    # Use a Docker-shared working path (the macOS host's /tmp may be a private VM path).
    with tempfile.TemporaryDirectory(dir=args.output.resolve().parent) as t,TestDatabase() as db:
        root=Path(t)/"work";open_desk(root,args.source,json.loads(args.inventory.read_text()),args.starter)
        for stage in range(2,args.stage+1):
            from .team.train import git
            git(root,"fetch","--no-tags",str(args.starter.resolve().parent/f"combined/r{stage}.bundle"),f"refs/heads/released-{stage}")
            git(root,"merge","--no-edit","--no-ff","FETCH_HEAD")
        upstream=Path(__file__).resolve().parents[1]/"public/native_tests.py"
        with args.output.open("wb") as f:
            rc=subprocess.run(["docker","run","--rm","--network","none","--cpus","2","--memory","1800m","--memory-swap","1800m",
                "-e","GIT_CONFIG_COUNT=1","-e","GIT_CONFIG_KEY_0=safe.directory","-e","GIT_CONFIG_VALUE_0=/work",
                "-v",db.volume+":/pg:ro","-v",f"{root}:/work:ro","-v",f"{upstream}:/ci.py:ro",
                "--entrypoint","python3","lwm-chaos:dev","/ci.py","--maxfail=4","-rs",*(["--run-slow"] if args.include_slow else []),
                *(["-k",args.selection] if args.selection else [])],stdout=f,stderr=subprocess.STDOUT)
        raise SystemExit(rc.returncode)
