"""Public reader for the flight table protocol. The mission values are nominal."""
from dataclasses import dataclass
import gzip
from pathlib import Path

@dataclass
class Dispatch:
    horizon:int
    attendance:int
    incident:int
    fleet:list
    stations:list
    jobs:list
    arcs:list
    solar:list
    closures:list
    locked:list
    prior:list
    cancelled:list

def load(path):
    path=Path(path)
    op=gzip.open if path.suffix==".gz" else open
    with op(path,"rt") as f:
        tag,*fields=f.readline().split()
        if tag!="ORBIT2" or len(fields)!=12:raise ValueError("mission header")
        horizon,stage,incident,*sizes=map(int,fields)
        if any(n<0 for n in sizes):raise ValueError("negative table size")
        tables=[]
        for i,n in enumerate(sizes):
            rows=[]
            for _ in range(n):
                row=tuple(map(int,f.readline().split()))
                if not row or (i<6 and len(row)!=(9,4,10,13,3,3)[i]) or (i==8 and len(row)!=1):
                    raise ValueError(f"incomplete table {i}")
                if i in (6,7) and (len(row)<2 or row[1]<0 or len(row)!=2+2*row[1]):raise ValueError("packet manifest")
                rows.append(row)
            tables.append(rows)
        if f.read().strip():raise ValueError("trailing mission content")
    return Dispatch(horizon,stage,incident,*tables)
