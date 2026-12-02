"""Release one shift of workshop material; private seeds, scores and programs stay on the host."""
import argparse
from pathlib import Path
import shutil
from .fleet import issue
from .instances import generate,revised_shift

TASK=Path(__file__).resolve().parents[1]


def deliver(root,stage):
    root=Path(root)
    if stage==1:
        root.mkdir(exist_ok=True,parents=True)
        shutil.copytree(TASK/"public/starter",root,dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        shutil.copytree(TASK/"sdk",root/"sdk",dirs_exist_ok=True)
        shutil.copy2(TASK/"author/verifier.cpp",root/"sdk/check_schedule.cpp")
        (root/"WIRE.md").write_text((TASK/"public/WIRE.md").read_text().rstrip()+"\n\n"+
                                   (TASK/"public/OPERATIONS.md").read_text())
    issue(root,stage)
    path=root/"instances"/("dev" if stage==1 else f"r{stage}")
    path.mkdir(parents=True,exist_ok=True)
    count=(32,9,11,13,7)[stage-1]
    for j in range(count):
        # Small, reproducible development draws cover varied contact geometry. Independent seeds
        # and fleet sizes separate these examples from the host evaluation population.
        n=(64+(j*11)%20 if j%4==0 else 188+(j*7)%65 if j%4==3 else 115+(j*13)%45)+stage*4;ns=6+(j+2*stage)%9
        m=generate(310000+stage*100+j,"ABCD"[(j+stage-1)%4],ns,n,min(ns,6),2400+(j%4)*900)
        if stage>=4 and j%3==0:m=revised_shift(m,55555+j,(),m.horizon//3,3)
        m.write(path/f"dispatch-{stage}-{j+1:02d}.mission")
    orders=root/"orders";orders.mkdir(exist_ok=True)
    (orders/"desk-history.md").write_text("\n\n".join((TASK/"public/orders"/f"{i:02d}.md").read_text().rstrip() for i in range(1,stage+1))+"\n")
    return path


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);p.add_argument("stage",type=int,choices=range(1,6))
    a=p.parse_args();deliver(a.directory,a.stage)
