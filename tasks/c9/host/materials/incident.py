"""Capture clock and lock evidence under a fixed staging schedule."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,time
from ..cluster import Cluster
from ..runtime_images import image as runtime_image
from ..flow import Line,admission


def recover_signals(image,require_cycle=True):
    records=[]
    def mark(source,topic,observed):
        records.append(dict(source=source,topic=topic,observed=observed))
    with Cluster({n:image for n in Cluster.names},trace_owners=True) as c:
        l=Line(c)
        e0=admission("EU-Tenant-1",1,gross_minor=10000,ingress_ts=172799)
        e1=admission("EU-Tenant-1",2,gross_minor=10000,ingress_ts=172814)
        for e in (e0,e1):l.deliver(e,e["ingress_ts"])
        postings=l.request("ledger","changes",{"after":0,"limit":5})["entries"]
        mark("daybook","effective-window",[dict(binding=r["effective_at"],stored=r["posted_at"],basis_sheet=r["authority"],commission=r["fee_atoms"]) for r in postings])
        mark("egress","cache-window",c.observations("cache"))
        mark("host-clock","clock-sequence",[e0["ingress_ts"],e1["ingress_ts"]])

        ready=l.request("dispatcher","take",{"partition":"booking.lifecycle","now":172815,"ttl":1,"limit":64})
        mark("carrier","drained-lane",{"available":len(ready),"routing_class":"booking.lifecycle"})
        l.request("ledger","fund",{"pool":"evening","units":64})
        def hold(i):return {"pool":"evening","merchant":"Alpine","units":1,"ticket":f"0800-{i:03}"}
        for i in range(16):l.request("orders","reserve",hold(i))
        jobs=[]
        for i in range(16):
            jobs.extend([("orders","reserve",hold(16+i)),("ledger","sweep",{"ticket":hold(i)["ticket"],"operation":f"retire-{i}"})])

        sample_script="""import sqlite3,time,json
c=sqlite3.connect('/data/service.db',timeout=0)
out=[]
for i in range(20):
    try:
        c.execute('BEGIN IMMEDIATE');c.rollback();busy=False
    except sqlite3.OperationalError as e:
        if 'locked' not in str(e):raise
        busy=True
    out.append([time.monotonic_ns(),busy]);time.sleep(.025)
print(json.dumps(out))
"""
        def sample(slot):
            result=c.docker("run","--rm","--network","none","--user","65534",
                         "-v",f"{c.id}-{slot}-state:/data",runtime_image("python"),"python","-c",sample_script)
            return json.loads(result.stdout)
        def open_readers(slot):
            program="""import sqlite3,json,time
handles=[];lat=[]
for i in range(64):
    before=time.monotonic_ns()
    c=sqlite3.connect('file:/data/service.db?mode=ro',uri=True,timeout=1)
    c.execute('select count(*) from sqlite_schema').fetchone();handles.append(c)
    lat.append((time.monotonic_ns()-before)/1e6)
print(json.dumps({'opened':len(handles),'max_acquire_ms':max(lat),'simultaneous':True}))
"""
            raw=c.docker("run","--rm","--network","none","--user","65534",
                         "-v",f"{c.id}-{slot}-state:/data:ro",runtime_image("python"),"python","-c",program)
            return json.loads(raw.stdout)
        with ThreadPoolExecutor(max_workers=5) as workers:
            pending=workers.submit(c.parallel,jobs,trace_calls=True)
            time.sleep(.1)
            observed={n:workers.submit(sample,n) for n in ("orders","ledger")}
            readers={n:workers.submit(open_readers,n) for n in ("orders","ledger")}
            for n,h in readers.items():mark("reader-"+n,"reader-admission",h.result())
            for n,handle in observed.items():mark("db-watch-"+n,"writer-availability",handle.result())
            replies=pending.result()
        from .incident_witness import trace_burst
        for fact in trace_burst(c,jobs,replies):
            mark(fact["source"],fact["topic"],fact["observed"])
        mark("gateway-watch","completion-latency",[{"owner":job[0],"operation":job[1],"ms":round(reply["ns"]/1e6,2),"status":reply["status"]}
            for job,reply in zip(jobs,replies,strict=True)])
        from .writer_graph import capture
        overlaps=capture(c)
        if require_cycle and not overlaps:raise ValueError("the two writers did not exhibit a common wait interval")
        mark("ownership-trace","writer-overlap",overlaps)
        mark("treasury-close","exposure-after",l.request("ledger","pool",{"pool":"evening"}))
        mark("system-health","reporting-audit",{"primary_requests":len(c.observations("dbguard")),"known_owner_count":2})
    return records


if __name__=="__main__":
    import sys
    Path(sys.argv[2]).write_text(json.dumps(recover_signals(sys.argv[1]),indent=2))
