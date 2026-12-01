"""Inspect the real participant mount and perform a complete offline starter build."""
import argparse
from pathlib import Path
from .materials import inventory,write
from .scenario import init
from .legacy import build
from .runtime import IMAGE,container,execute

def check(root):
    init(root)
    work=root/"work"
    build(work,IMAGE)
    (work/"target").mkdir(exist_ok=True)
    counts=inventory(work)
    with container(work) as name:
        steps=[
            ["cargo","build","--offline","--locked","--release","-p","harbor-store","-p","quay-logfmt"],
            ["cargo","test","--offline","--locked","--workspace"],
            ["python3","-m","unittest","discover","-s","tests"],
            ["sh","-c",'test ! -e /workspace/grade.py && test ! -e /workspace/reference && test ! -e /var/run/docker.sock && test -z "$ARK_API_KEY" && test ! -w /workspace/input && test -w /workspace/out'],
        ]
        for cmd in steps:
            result=execute(name,cmd,timeout=200)
            if result["status"]:
                raise RuntimeError(str(result)[-2000:])
    write(root/"preflight.json",counts)
    return counts

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    print(check(a.root.resolve()))
