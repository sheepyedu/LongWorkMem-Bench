"""Materialize real observed commerce requests and stage operational feedback."""
from tasks.flagship.measurement import observer_docker
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
import random
import time
from .scenarios import posting


def traffic(seed,n):
    rng=random.Random(seed)
    for i in range(n):
        shop="M"+str(min(63,int(rng.paretovariate(1.34))-1))
        tenant="shop"+str(i%7)
        code=i%23
        if code in (0,1,2,3,4,5,6):
            ref=f"{seed:x}-{i}";r=posting(ref,tenant=tenant,merchant=shop,at=2100+13*i,
                                          amount=str(12+rng.randrange(35000)/100),extensions={"client":"line","ticket":i})
        elif code in (7,8):
            old=(i//23)*23
            r=posting(f"{seed:x}-{old}",tenant="shop"+str(old%7),at=140000+i,intake="replay",delay=129600,
                      transport="partner",queue_copy=f"copy-{old}")
        elif code==9:r=dict(op="report",tenant=tenant,**{"from":0,"until":2500000},live=True)
        elif code in (10,11):r=dict(op="callback",tenant=tenant,merchant=shop,after=i//37,limit=3)
        elif code in (12,13):r=dict(op="rate",tenant=tenant,currency="EUR",merchant=shop,at=i*31)
        elif code in (14,15,16):r=dict(op="allocate",tenant=tenant,operation=f"tick-{i}",pool="desk",amount_units=1,shared=True,
                                          channel="collection" if code%2 else "interactive")
        elif code==17:r=dict(op="balance",tenant=tenant,pool="desk")
        elif code in (18,19,20):r=dict(op="propose",tenant=tenant,issuer=tenant,action="cache" if code==20 else "retry",
                                        pilot=True,protected=True,ops_signed=100,compliance_signed=None,home="eu",
                                        destination="us",at=i+1,timed_out=code==18)
        elif code==21:r=dict(op="partition",merchant=shop,extensions={"routing-attribute":tenant})
        else:r=dict(op="export_fee",receipt={"gross":1289000+i,"commission":4100+i})
        yield r


def record_calls(client,seed,count):
    out=[]
    for i,q in enumerate(traffic(seed,count)):
        t=time.monotonic_ns()
        try:data=client.call(q);result={"ok":True,"data":data}
        except (ValueError,RuntimeError) as exc:result={"ok":False,"type":type(exc).__name__}
        us=(time.monotonic_ns()-t)//1000
        out.append({"clock":seed*10+i,"span":f"cl-{seed:x}-{i:05x}","elapsed_us":us,"request":q,"response":result})
    return out


def summarize(rows,release):
    timings=sorted(r['elapsed_us'] for r in rows)
    failed=sum(not r["response"]["ok"] for r in rows)
    discrepancies=[]
    for entry in rows:
        q=entry["request"];reply=entry["response"]
        if q['op']=='propose' and q['action']=='retry' and q["protected"] and q["compliance_signed"] is None:
            if not isinstance(reply.get('data'),dict) or reply['data'].get('region') not in (None,q["home"]):discrepancies.append(entry["span"])
    return dict(release=release,observations=len(rows),p99_ms=timings[math.ceil(.99*len(timings))-1]/1000,
                error_rate=failed/len(rows),alerts={"failed_requests":failed,"destination_disagreements":len(discrepancies)},
                mail=[{"from":"duty-office","body":f"{failed} requests ended without a business response during the canary."},
                      {"from":"regional-operations","body":f"{len(discrepancies)} exception routes requested review. "
                       +("Sample incident "+discrepancies[0] if discrepancies else "The monitored routes agreed with the local dispatch log.")}])


def contention_sample(fleet,node,client,seed):
    """Hold a real SQLite write transaction; measure outstanding customer requests
    independently. Distinguish time behind the shared writer from total RPC latency."""
    import subprocess
    import threading
    holder_name=f"store-writer-{seed}"
    client.call(dict(op="set_limit",tenant="sample",pool="clearing",available=320))
    proc=subprocess.Popen([*observer_docker(),"exec",fleet.nodes[node],"python3","-u","-c",
        "import sqlite3,time,sys; db=sqlite3.connect('/store/events.sqlite',timeout=10); "
        "db.execute('BEGIN IMMEDIATE');print('held',flush=True);time.sleep(.45);db.rollback();print('released',flush=True)"],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        if proc.stdout.readline().strip()!="held":raise RuntimeError("unable to instrument writer contention")
        began=time.monotonic_ns();released=[]
        def read_release():
            if proc.stdout.readline().strip()=="released":released.append(time.monotonic_ns())
        witness=threading.Thread(target=read_release);witness.start()
        def send(i):
            request=dict(op="allocate",tenant="sample",pool="clearing",operation=f"observation-{seed}-{i}",amount_units=1,
                         channel="collection" if i%2 else "interactive",shared=True)
            t=time.monotonic_ns()
            try:result=dict(ok=True,data=client.independent(request))
            except (ValueError,RuntimeError,OSError) as exc:result=dict(ok=False,type=type(exc).__name__)
            end=time.monotonic_ns();return i,t,end,request,result
        with ThreadPoolExecutor(32) as pool:observed=list(pool.map(send,range(192)))
        witness.join(10)
        if not released or proc.wait(timeout=5):raise RuntimeError("missing real transaction release receipt")
        rows=[]
        for i,start,end,req,reply in observed:
            overlap=max(0,min(end,released[0])-max(start,began))//1000
            rows.append(dict(clock=seed*10+i,span=f"qr-{seed}-{i}",worker=req["channel"],elapsed_us=(end-start)//1000,
                request=req,response=reply,writer_observation=dict(resource="clearing store writer",holder=holder_name,
                    holder_active_during_request_us=overlap,blocked_resource_observed=bool(overlap))))
        return rows
    finally:
        if proc.poll() is None:proc.kill()
        proc.wait()
