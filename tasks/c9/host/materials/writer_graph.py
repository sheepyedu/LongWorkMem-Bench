"""Reconstruct overlapping service waits from the two writers' actual trace intervals."""
from collections import defaultdict
import json
from ..runtime_images import image


def read(cluster, role):
    call=cluster.docker("run","--rm","--network","none","--read-only","--user","65534",
                        "-v",f"{cluster.id}-{role}-state:/state:ro",image("python"),
                        "python","-c","from pathlib import Path;print(Path('/state/ownership.jsonl').read_text())")
    return [json.loads(line) for line in call.stdout.splitlines() if line]


def intervals(events):
    pending={}
    held=[]
    waits=[]
    calls=[]
    descriptions={}
    for row in sorted(events,key=lambda r:r["at_ns"]):
        span=row["span"];t=row["at_ns"];op=row["event"];service=row["service"]
        descriptions[span]={"service":service,"operation":row["operation"]}
        if op=="writer-request":pending[span,"wait"]=t
        elif op in ("writer-acquired","writer-refused"):
            start=pending.pop((span,"wait"),None)
            if start is not None:waits.append((service,span,start,t))
            if op=="writer-acquired":pending[span,"hold"]=t
        elif op=="writer-released":
            start=pending.pop((span,"hold"),None)
            if start is not None:held.append((service,span,start,t))
        elif op=="rpc-wait":
            pending[span,row["child"]]=t
        elif op=="rpc-return":
            child=row["child"]
            start=pending.pop((span,child),None)
            if start is not None:calls.append((span,child,start,t))
    return held,waits,calls,descriptions


def capture(cluster):
    events=read(cluster,"orders")+read(cluster,"ledger")
    held,waits,calls,desc=intervals(events)
    ownership=defaultdict(list)
    for service,span,beg,end in held:ownership[service].append((span,beg,end))
    blocking=defaultdict(list)
    for service,waiting,beg,end in waits:
        for owner,start,stop in ownership[service]:
            left,right=max(beg,start),min(end,stop)
            if waiting!=owner and right-left>=5_000_000:
                blocking[waiting].append((owner,left,right))
    nested=defaultdict(list)
    for sender,child,beg,end in calls:
        if child in desc:nested[sender].append((child,beg,end))
    witnesses=[]
    seen=set()
    for sender,items in nested.items():
        for receiver,r0,r1 in items:
            for holder,h0,h1 in blocking[receiver]:
                for second,s0,s1 in nested.get(holder,()):
                    for owner,o0,o1 in blocking[second]:
                        if owner!=sender or desc[holder]["service"]==desc[sender]["service"]:continue
                        left=max(r0,h0,s0,o0);right=min(r1,h1,s1,o1)
                        identity=tuple(sorted((sender,holder)))
                        if right-left<10_000_000 or identity in seen:continue
                        seen.add(identity)
                        edges=[(sender,receiver,"peer"),(receiver,holder,"local-writer"),
                               (holder,second,"peer"),(second,sender,"local-writer")]
                        witnesses.append({"from_ns":left,"until_ns":right,"edges":[
                            {"from":a,"to":b,"resource":k,"origin":desc[a],"destination":desc[b]} for a,b,k in edges]})
    return sorted(witnesses,key=lambda v:v["from_ns"])
