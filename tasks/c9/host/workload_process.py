"""Drive the independent load injector and physically hold the delayed booking consumer."""
import json
import subprocess
import tempfile
import time


def run(cluster, probe, orders, backlog, batch):
    docker=["docker"]+(["--context",cluster.context] if cluster.context else [])
    args=docker+["exec","-i",probe,"python","-u","/tmp/load_worker.py","--coordinate-backlog",
                 "--orders",str(orders),"--backlog",str(backlog),"--live-batch",str(batch)]
    role=cluster.id+"-orders"
    receipt=[]
    result=None
    paused=False
    with tempfile.TemporaryFile(mode="w+t") as errors:
        child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,text=True)
        try:
            for line in child.stdout:
                obj=json.loads(line)
                phase=obj.get("phase_request")
                if phase:
                    if result is not None:raise RuntimeError("unexpected workload coordination after completion")
                    if phase=="hold" and not receipt:
                        cluster.docker("pause",role)
                        paused=True
                    elif phase=="resume" and paused:
                        cluster.docker("unpause",role)
                        paused=False
                    else:
                        raise RuntimeError("unexpected sequence of backlog boundaries")
                    raw=cluster.docker("inspect","--format","{{.State.Paused}}",role).stdout.strip()
                    if raw!=str(paused).lower():
                        raise RuntimeError("kernel state did not match requested backlog operation")
                    receipt.append({"phase":phase,"paused":paused,"host_monotonic_ns":time.monotonic_ns(),
                                    "admitted_by_injector":obj["admitted"]})
                    child.stdin.write(json.dumps({"ack":phase})+"\n");child.stdin.flush()
                elif result is None:
                    result=obj
                else:
                    raise RuntimeError("load worker emitted multiple final observations")
            if child.wait()!=0 or result is None:
                errors.seek(0);raise RuntimeError("trusted load worker failed: "+errors.read()[-1600:])
            if result.get("workload_status")=="complete":
                if [p["admitted_by_injector"] for p in receipt]!=[orders-backlog,orders]:
                    raise RuntimeError("consumer hold did not bracket the complete delayed cohort")
            result["backlog_boundaries"]=receipt
            return result
        finally:
            if paused:cluster.docker("unpause",role)
            child.stdin.close()
            if child.poll() is None:child.kill();child.wait()
            child.stdout.close()
