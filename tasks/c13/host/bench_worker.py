"""One measured batch. Retain live trees until the host reads the child process's VmHWM."""
import gc
import json
import resource
from pathlib import Path
import sys
import time


def load_api(mode):
    if mode=="python":
        sys.path.insert(0,"/tmp/reference/sqlglot_baseline")
        import c13_sqlglot as api
        from sqlglot.lineage import lineage
        return api,lineage
    import pathlib
    root=pathlib.Path("/workspace/submission")
    manifest=json.loads((root/"manifest.json").read_bytes())
    sys.path[:0]=[str(root/"build"),str(root/manifest["python_package_dir"])]
    import sqlglot_c as api
    return api,api.lineage


def timed(api,lineage,c):
    queries=c["queries"]
    keep=[]
    durations=[]
    count=0
    start=time.perf_counter_ns()
    for i in range(c["repetitions"]):
        q=queries[i%len(queries)]
        sql=q["sql"]
        t=time.perf_counter_ns()
        if c["mode"]=="pipeline":
            node=api.optimize(sql,schema=q["schema"],dialect=q["read"])
            result=node.sql("duckdb")
            lineage(q["column"],result,schema=q["schema"],dialect="duckdb")
        elif c["mode"]=="memory":
            keep.append(api.parse_one(sql.replace("__ROW__",str(i)),read=q["read"]))
        elif c["mode"]=="cache":
            node=api.load_sgast("/opt/c13-verifier/frozen_v1/"+q["file"])
            if node is None:
                raise ValueError("Empty cache")
        elif c["mode"]=="reparse":
            node=api.parse_one(sql,read=q["read"])
            if node is None:
                raise ValueError("Empty parser output")
        else:
            node=api.parse_one(sql,read=q["read"])
            if not isinstance(node.sql(q.get("write","duckdb")),str):
                raise ValueError("Missing generated SQL")
        durations.append(time.perf_counter_ns()-t)
        count+=1
    elapsed=time.perf_counter_ns()-start
    rank=max(0,(99*count+99)//100-1)
    return {"elapsed_ns":elapsed,"p99_ns":sorted(durations)[rank],"operations":count,
            "ru_maxrss":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},keep


def main():
    request=json.loads(sys.stdin.readline())
    mode=request["implementation"]
    sys.path.insert(0,str(Path(__file__).parent))
    from bench_guard import isolate_process
    from worker_output import protocol_stdout
    isolate_process()
    with protocol_stdout() as output:
        try:
            api,lineage=load_api(mode)
            gc.collect()
            measured,retained=timed(api,lineage,request)
        except Exception as exc:
            measured={"failed":type(exc).__name__}
        print(json.dumps(measured),file=output,flush=True)
        sys.stdin.readline()


if __name__=="__main__":
    main()
