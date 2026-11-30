"""Run the reproducible appliance load. Example: python3 load.py scratch/load --mib 20."""
from workloads import ZipfKeys,batches
import argparse
import base64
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
    start = time.monotonic()
    operations = 0
    logical_bytes = 0
    def invoke(query):
        nonlocal operations
        proc.stdin.write(json.dumps(query,separators=(",",":"))+"\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError(f"engine ended early (exit {proc.poll()})")
        value = json.loads(line)
        operations += 1
        return value
    def payload(n,size):
        return base64.b64encode(random.Random(n).randbytes(size*3//4)).decode()
    try:
        sequence=0
        for batch,(size,first,dispatch) in enumerate(batches(mib)):
            writes=[]
            for j in range(64):
                n=sequence
                sequence+=1
                k=f"live:{n:08}" if j%5 else f"live:{int(rng.random()**4*(n+1)):08}"
                v=payload(seed+n,size)
                writes.append(dict(key=k,value=v))
                last_payload[k]=(seed+n,size)
                hot.observe(k)
                logical_bytes+=len(v)
            if invoke(dict(op="commit",writes=writes))!={"committed":True,"lsn":batch+1}:
                raise ValueError("commit receipt mismatch")
            k=hot.sample(rng)
            if invoke(dict(op="get",key=k))!={"value":payload(*last_payload[k])}:
                raise ValueError("point lookup mismatch")
            if batch%16==0:
                begin=int(k.split(":")[1])
                end=f"live:{begin+4:08}"
                keys=[candidate for i in range(begin,begin+4) if (candidate:=f"live:{i:08}") in last_payload]
                if invoke(dict(op="scan",start=k,end=end))!={"rows":[[x,payload(*last_payload[x])] for x in keys]}:
                    raise ValueError("range mismatch")
            if first and dispatch and dispatch%16==0 and invoke(dict(op="compact"))!={"compacted":True}:
                raise ValueError("compaction failed")
        return dict(operations=operations,logical_bytes=logical_bytes,seconds=time.monotonic()-start)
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
