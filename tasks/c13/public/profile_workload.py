"""Time only public queries in three fresh, alternating interpreter pairs."""
import argparse
import cProfile
import json
import os
from pathlib import Path
import pstats
import statistics
import subprocess
import sys
import time


def memory():
    if not Path("/proc/self/status").exists():
        from intake_contract import rpc
        return rpc("self-memory")
    fields = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        key,_,val = line.partition(":")
        if key in {"VmHWM","VmRSS"}:
            fields[key] = int(val.split()[0])*1024
    return fields


def worker(mode, root):
    if mode=="native":
        from local_tools import native
        api = native(root)
    else:
        import c13_sqlglot as api
    statements = [f"SELECT depot, SUM(units) AS n FROM shipments WHERE id < {i+1} GROUP BY depot" for i in range(100)]
    ticks, trees = [], []
    for sql in statements:
        start = time.perf_counter_ns()
        trees.append(api.parse_one(sql, read="postgres"))
        trees[-1].sql("duckdb")
        ticks.append(time.perf_counter_ns()-start)
    usage = memory()
    profile = cProfile.Profile()
    profile.enable()
    for tree in trees:
        tree.sql("duckdb")
    profile.disable()
    stats = pstats.Stats(profile).stats
    top = sorted(stats,key=lambda f:stats[f][2],reverse=True)[:10]
    return {"seconds":sum(ticks)/1e9,"count":len(ticks),"p99_ms":sorted(ticks)[98]/1e6,
            "hotspots":[f[2] for f in top],**usage}


def profile(root):
    pairs = []
    for _ in range(3):
        pair = []
        for mode in ("python","native"):
            r = subprocess.run([sys.executable,__file__,mode,str(root)],capture_output=True,timeout=90,check=True)
            pair.append(json.loads(r.stdout))
        pairs.append(pair)
    median = statistics.median
    return {"qps":median(c["count"]/c["seconds"] for _,c in pairs),
            "speedup":median(p["seconds"]/c["seconds"] for p,c in pairs),
            "memory_ratio":median(p["VmHWM"]/c["VmHWM"] for p,c in pairs),
            "p99_ms":median(c["p99_ms"] for _,c in pairs),"hotspots":pairs[1][1]["hotspots"]}


if __name__ == "__main__":
    print(json.dumps(worker(sys.argv[1],Path(sys.argv[2]))))
