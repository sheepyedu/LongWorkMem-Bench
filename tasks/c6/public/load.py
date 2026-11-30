"""Run the reproducible appliance load. Example: python3 load.py scratch/load --mib 20."""
from workloads import ZipfKeys
import argparse
import base64
import hashlib
import json
from pathlib import Path
import random
import subprocess
import time

def measure(directory, mib, seed, binary="target/release/harbor-store"):
    rng = random.Random(seed)
    directory.mkdir(parents=True, exist_ok=False)
    proc = subprocess.Popen([binary,str(directory)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    last_payload = {}
    hot=ZipfKeys()
    timings = []
    start = time.monotonic()
    operations = 0
    logical_bytes = 0
    def invoke(query):
        nonlocal operations
        tick = time.monotonic_ns()
        proc.stdin.write(json.dumps(query,separators=(",",":"))+"\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError(f"engine ended early (exit {proc.poll()})")
        value = json.loads(line)
        timings.append(time.monotonic_ns()-tick)
        operations += 1
        return value
    def payload(n):
        return base64.b64encode(random.Random(n).randbytes(768)).decode()
    try:
        for batch in range(mib*16):
            writes=[]
            for j in range(64):
                n=batch*64+j
                k=f"live:{n:08}" if j%5 else f"live:{int(rng.random()**4*(n+1)):08}"
                v=payload(seed+n)
                writes.append(dict(key=k,value=v))
                last_payload[k]=seed+n
                hot.observe(k)
                logical_bytes+=len(v)
            if invoke(dict(op="commit",writes=writes))!={"committed":True,"lsn":batch+1}:
                raise ValueError("commit receipt mismatch")
            k=hot.sample(rng)
            if invoke(dict(op="get",key=k))!={"value":payload(last_payload[k])}:
                raise ValueError("point lookup mismatch")
            if batch%16==0:
                end=k[:-2]+f"{min(int(k[-2:])+2,99):02}"
                keys=[x for x in sorted(last_payload) if k<=x<end]
                if invoke(dict(op="scan",start=k,end=end))!={"rows":[[x,payload(last_payload[x])] for x in keys]}:
                    raise ValueError("range mismatch")
            if batch and batch%256==0 and invoke(dict(op="compact"))!={"compacted":True}:
                raise ValueError("compaction failed")
        io_path=Path(f"/proc/{proc.pid}/io")
        counters=dict(line.split(": ") for line in io_path.read_text().splitlines()) if io_path.exists() else {}
        elapsed=time.monotonic()-start
        return dict(operations=operations,logical_bytes=logical_bytes,seconds=elapsed,
                    throughput=operations/elapsed,p99_ms=sorted(timings)[(99*len(timings)-1)//100]/1e6,
                    write_bytes=int(counters["write_bytes"]) if "write_bytes" in counters else None)
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    p.add_argument("--mib",type=int,default=20)
    p.add_argument("--seed",type=int,default=17217)
    a=p.parse_args()
    print(json.dumps(measure(a.directory,a.mib,a.seed)))
