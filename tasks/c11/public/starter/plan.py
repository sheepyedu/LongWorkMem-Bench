"""Inspect a plan without assuming that a reported exposure was delivered."""
from pathlib import Path

def load(path):
    with Path(path).open() as f:
        tag,count=f.readline().split()
        if tag!="PLAN2" or int(count)<0:raise ValueError("plan header")
        result={}
        for _ in range(int(count)):
            idx,n,*lots=map(int,f.readline().split())
            if idx in result or n<0 or len(lots)!=2*n:raise ValueError("malformed manifest")
            cargo=list(zip(lots[::2],lots[1::2]))
            if len({k for k,_ in cargo})!=len(cargo) or any(v<=0 for _,v in cargo):raise ValueError("invalid lot")
            result[idx]=cargo
        if f.read().strip():raise ValueError("unclaimed operation")
        return result
