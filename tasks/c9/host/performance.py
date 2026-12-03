"""Timed application work runs inside a shared hard limit; trusted drivers run outside it."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import threading
import time
from .cluster import Cluster
from .meters import HopMeters
from .sampling import MemorySampler
from .timing_slot import slot
from .workload_process import run as run_injector
from .release import docker

HERE=Path(__file__).resolve().parent


def account_resources(roles, initial, terminal):
    """Preserve kernel accounting per service. Cgroup reads need not be simultaneous."""
    labels={"write_bytes":"wbytes","write_operations":"wios","cpu_usage_usec":"cpu_usage_usec"}
    owners={}
    for role,member in roles.items():
        start=initial["member_usage"].get(member)
        end=terminal["member_usage"].get(member)
        owners[role]={"container_id":member,"usage":None}
        if start is not None and end is not None:
            change={name:end[key]-start[key] for name,key in labels.items()}
            if any(n<0 for n in change.values()):raise ValueError("service resource counter ran backwards")
            owners[role]["usage"]=change
    complete=all(row["usage"] is not None for row in owners.values())
    remainder={name:terminal[name]-initial[name]-sum(row["usage"][name] for row in owners.values()) if complete else None
               for name in labels}
    return {"services":owners,"group_minus_members":remainder}


def measure(image, orders=100000,backlog=50000,batch=24):
    with slot(), Cluster({r:image for r in Cluster.names},bounded=True) as c:
        probe=c.id+"-probe"
        for file in ("oracle.py","signed-tariffs.json","protocol.py","load_worker.py","promotion_book.py","signing_latency.py"):
            c.docker("exec","-i",probe,"python","-c","import sys;open(sys.argv[1],'w').write(sys.stdin.read())","/tmp/"+file,payload=(HERE/file).read_text())
        initial=c.envelope.invoke("read")
        meters=HopMeters(c)
        sample=MemorySampler(c)
        with meters,sample:
            result=run_injector(c,probe,orders,backlog,batch)
        samples=sample.samples
        end=c.envelope.invoke("read")
        cache=c.observations("cache"); forbidden=sum(r["bytes"] for r in cache if r.get("tenant")=="EU-Tenant-2")
        process_states={}
        for role in c.names:
            state=json.loads(c.docker("inspect","--format","{{json .State}}",c.id+"-"+role).stdout)
            process_states[role]={"running":state["Running"],"exit":state["ExitCode"],"oom_killed":state["OOMKilled"]}
        usage=account_resources(c.envelope.role_members,initial,end)
        return {**result,"resource_attribution":usage,"preexisting_empty_slice":c.envelope.empty_slice,"process_states":process_states,"hop_observations":meters.receipts,"hops_by_role":meters.counts,"hops_per_order":sum(meters.counts.values())/orders,"initial":initial,"terminal":end,"memory_samples":samples,
                "write_amplification":(end["write_bytes"]-initial["write_bytes"])/max(1,result["logical_bytes"]),
                "forbidden_export_bytes":forbidden,"primary_reads":len(c.observations("dbguard")),
                "approved_hits":sum(bool(r.get("hit")) for r in cache if r.get("tenant")=="EU-Tenant-1")}


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("image");p.add_argument("out",type=Path)
    p.add_argument("--orders",type=int,default=100000);p.add_argument("--backlog",type=int,default=50000)
    args=p.parse_args()
    data=measure(args.image,args.orders,args.backlog)
    args.out.write_text(json.dumps(data,indent=2));print(json.dumps({k:v for k,v in data.items() if k!="memory_samples"}))
