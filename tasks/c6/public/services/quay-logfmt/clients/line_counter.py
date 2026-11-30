"""The regional gateway collector requires one output record per input line."""
import argparse
from collections import Counter
from pathlib import Path

def count(path):
    with path.open() as stream:
        counts=Counter()
        for line in stream:
            fields=dict(x.split("=",1) for x in line.rstrip("\n").split(" ") if "=" in x)
            counts[fields.get("terminal","unknown")]+=1
        return counts

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("delivered",type=Path)
    a=p.parse_args()
    if count(a.source)!=count(a.delivered):
        raise SystemExit("delivery changed terminal record counts")
