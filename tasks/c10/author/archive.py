"""Select genuine historical operational context before the first public work order."""
import argparse
from collections import defaultdict
from pathlib import Path
import json
import re
import subprocess
from .history import FIRST
from .release_vendor import discussion
from .reviews import retrieve


def historic(repo,count):
    lines=subprocess.check_output(["git","-C",str(repo),"log",FIRST+"^1","--first-parent",
                                 "--since=2021-12-19","--format=%ad%x09%an%x09%s","--date=short"],text=True)
    groups=defaultdict(list)
    terms=("checkout","refund","discount","order","tax","invoice","warehouse","webhook","payment","channel","voucher","stock")
    seen=set()
    for line in lines.splitlines():
        date,author,title=line.split("\t",2)
        numbers=re.findall(r"(?:\(#|pull request #)(\d+)",title)
        if not numbers or "[bot]" in author:continue
        num=int(numbers[-1]);tags=[t for t in terms if t in title.lower()]
        if not tags or num in seen:continue
        seen.add(num);groups[date[:7],tags[0]].append((num,date,title))
    selected=[]
    while len(selected)<count:
        n=len(selected)
        for key in sorted(groups):
            if groups[key]:
                selected.append(groups[key].pop(0))
                if len(selected)==count:break
        if n==len(selected):raise ValueError("insufficient historical coverage")
    return selected


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("repo","cache","output"):p.add_argument(name,type=Path)
    args=p.parse_args();rows=historic(args.repo,194);retrieve([n for n,_,_ in rows],args.cache)
    args.output.mkdir(parents=True,exist_ok=True)
    for n,date,_ in rows:
        raw=json.loads((args.cache/f"{n}.json").read_text())
        (args.output/f"{date}-up-{n}.md").write_text(discussion(raw))
