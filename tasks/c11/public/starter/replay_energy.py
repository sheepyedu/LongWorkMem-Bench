"""Replay nominal battery evolution for a selected vehicle from its submitted plan."""
import argparse,math
from pathlib import Path
from wire import load
from plan import load as load_plan
def trace(m,ops,s):
    v=m.fleet[s];charge=v[4];events={0:[0,0],m.horizon:[0,0]};pose=(0,0,0)
    def delta(t,d):events.setdefault(t,[0,0])[1]+=d
    for sat,t,k in m.solar:
        if sat==s:events.setdefault(t,[0,0])[0]=k+1
    for idx in sorted(ops,key=lambda k:m.arcs[k][3]):
        a=m.arcs[idx];rx=a[0]==1 and a[2]==s
        if a[1]!=s and not rx:continue
        new=a[8:11] if rx else a[5:8];d=max(abs(l-r) for l,r in zip(new,pose));pose=new
        dt=math.ceil(d/v[7]+math.sqrt(d/6000))+(4 if v[7]<8000 else 2) if d else 0
        draw=(a[11]+1)//2 if rx else a[11]
        delta(a[3]-dt,15);delta(a[3],draw-15);delta(a[4],-draw)
    last=0;load_w=0;sun=0
    for t,(new,dd) in sorted(events.items()):
        charge=min(v[3],charge+(t-last)*(sun*4-12-load_w));yield t,charge
        if new:sun=new-1
        load_w+=dd;last=t
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mission");p.add_argument("plan");p.add_argument("vehicle",type=int);a=p.parse_args()
    for t,q in trace(load(a.mission),load_plan(a.plan),a.vehicle):print(t,q)
