"""Run C13 API workloads under an instrumented interpreter inside the private verifier."""
from collections import Counter
import gc
import json
from pathlib import Path
import sys
import threading

HERE=Path(__file__).parent


def load():
    root=Path("/workspace/submission")
    manifest=json.loads((root/"manifest.json").read_bytes())
    sys.path[:0]=[str(root/"build"),str(root/manifest["python_package_dir"]),str(HERE)]
    import sqlglot_c
    return sqlglot_c


def concurrent(api):
    barrier=threading.Barrier(4,timeout=30)
    counts=[0]*4
    errors=[]
    source="SELECT id,COALESCE(units,0) AS mass FROM shipments WHERE id BETWEEN 3 AND 29 ORDER BY id"
    schema={"shipments":{"id":"INT","units":"INT"}}
    def work(slot):
        try:
            dialect=("postgres","duckdb","spark","bigquery")[slot]
            expected=api.parse_one(source,read=dialect).sql("duckdb")
            barrier.wait()
            for _ in range(1500):
                tree=api.parse_one(source,read=dialect)
                if tree.sql("duckdb")!=expected:
                    raise ValueError("Concurrent generator mismatch")
                generated=api.optimize(tree,schema=schema,dialect=dialect).sql("duckdb")
                if not generated:
                    raise ValueError("Empty optimized SQL")
                counts[slot]+=1
        except Exception as exc:
            errors.append(type(exc).__name__)
    threads=[threading.Thread(target=work,args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return {"completed":sum(counts),"expected":6000,"threads":counts,"exceptions":errors}


def basic(api):
    from query_worker import evaluate
    jobs=json.loads((HERE/"inputs.json").read_text())
    failures=Counter()
    completed=Counter()
    for op,case in jobs:
        try:
            result=evaluate(api,op,case)
            if result is None:
                raise ValueError("Missing result")
            completed[op]+=1
        except Exception as e:
            failures[type(e).__name__]+=1
    gc.collect()
    return {"completed":sum(completed.values()),"groups":dict(completed),
            "expected":len(jobs),"exceptions":dict(failures)}


def main():
    if "--startup" in sys.argv:
        print(json.dumps({"interpreter_control":True}),flush=True)
        return
    sys.path.insert(0,str(HERE))
    from worker_output import protocol_stdout
    prefix="\nC13-WORKLOAD " if "--lsan" in sys.argv else ""
    with protocol_stdout() as output:
        api=load()
        result=concurrent(api) if "--threads" in sys.argv else basic(api)
        print(prefix+json.dumps(result),file=output,flush=True)


if __name__=="__main__":
    main()
