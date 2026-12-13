"""Trusted control-plane HTTP client, run through stdin in its own container."""
from http.client import HTTPConnection, HTTPException
import json
import sys
import time

pool={}


def exchange(q, pool=pool):
    key=q["role"],q["port"]
    payload=q["payload"]
    if key not in pool:
        pool[key]=HTTPConnection(*key,timeout=q.get("timeout",30))
    conn=pool[key]
    start=time.monotonic_ns()
    clock=time.time_ns()
    headers={"Content-Type":"application/json"}
    if "client_span" in q:headers["X-Clearing-Span"]=q["client_span"]
    def observation(**fields):
        end=time.monotonic_ns()
        if "client_span" in q:
            fields.update(client_span=q["client_span"],sent_ns=start,done_ns=end,
                          wall_sent_ns=clock,wall_done_ns=time.time_ns())
        return {**fields,"ns":end-start}
    try:
        conn.request("POST" if payload is not None else "GET",q["path"], payload,
                     headers)
        res=conn.getresponse()
        body=res.read(16*1024*1024+1)
        if len(body)>16*1024*1024:
            raise ValueError("response too large")
        return observation(status=res.status,body=body.decode())
    except (ValueError, OSError, EOFError, HTTPException) as e:
        pool.pop(key,None)
        conn.close()
        return observation(status=0,error=str(e))


def parallel(queries):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    if not 1<=len(queries)<=128:raise ValueError("invalid parallel workload")
    barrier=threading.Barrier(len(queries))
    def one(q):
        local={}
        try:
            barrier.wait(timeout=8)
            return exchange(q,local)
        finally:
            for connection in local.values():connection.close()
    with ThreadPoolExecutor(max_workers=len(queries)) as workers:
        return list(workers.map(one,queries))


if __name__=="__main__":
    for line in sys.stdin:
        try:
            q=json.loads(line)
            response=parallel(q["parallel"]) if "parallel" in q else exchange(q)
        except Exception as e:response={"status":0,"error":repr(e)}
        print(json.dumps(response,separators=(",",":")),flush=True)
