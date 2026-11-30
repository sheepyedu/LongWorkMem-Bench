"""Measure a checked mixed workload from outside the engine cgroup."""
import base64
import json
import math
from pathlib import Path
import random
import selectors
import subprocess
import tempfile
import time
import uuid
from contextlib import contextmanager
from .probes import same
from .public.workloads import ZipfKeys
from .runtime import container,execute

# Public workload contract points to 300 MiB of uncompressed user values.
# Rates are per protocol call. The published edition pins these author-side anchors.
ANCHORS={"throughput":(4.,160.),"p99":(0.25,15.),"write_amplification":(1/18,1/1.6)}

def fraction(value,anchors):
    if not math.isfinite(value) or value<=0:
        return 0.
    lo,hi=anchors
    return min(1.,max(0.,math.log(value/lo)/math.log(hi/lo)))

@contextmanager
def load_volume(image):
    volume="harbor-perf-"+uuid.uuid4().hex
    subprocess.run(["docker","volume","create",volume],check=True,stdout=subprocess.DEVNULL)
    try:
        subprocess.run(["docker","run","--rm","--network","none","--cap-drop","ALL","-v",volume+":/perf",image,"chmod","1777","/perf"],check=True)
        yield volume
    finally:
        subprocess.run(["docker","volume","rm",volume],check=True,stdout=subprocess.DEVNULL)

def measure(t,image,mib=300,seed=17217):
    rng=random.Random(seed)
    start=time.monotonic()
    deadline=start+900
    times=[]
    state={}
    hot=ZipfKeys()
    physical=0
    def val(n):
        return base64.b64encode(random.Random(n).randbytes(768)).decode()
    with load_volume(image) as volume, container(t.root/"snapshots/8",image,memory="64m",writable=(),mounts=[(t.area,"/eval","ro"),(volume,"/perf","rw")]) as name:
        def begin():
            return subprocess.Popen(["docker","exec","-i",name,"sh","-c",'echo $$ > /tmp/engine.pid; exec /eval/target/release/harbor-store /perf/load'],
                                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
        def send(request,expected):
            tick=time.monotonic()
            proc.stdin.write(json.dumps(request,separators=(",",":")).encode()+b"\n")
            proc.stdin.flush()
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                if not sel.select(max(0,deadline-time.monotonic())):
                    raise TimeoutError("engine response deadline")
            line=proc.stdout.readline(1<<20)
            if not line or not same(json.loads(line),expected):
                raise ValueError("load response mismatch")
            times.append(time.monotonic()-tick)
        def stop():
            result=execute(name,["sh","-c",'cat /proc/$(cat /tmp/engine.pid)/io'])
            if result["status"]:
                raise RuntimeError("unavailable engine I/O counter")
            counters=dict(line.split(": ") for line in result["stdout"].splitlines())
            proc.stdin.close()
            proc.wait(timeout=6)
            return int(counters["write_bytes"])
        tick=time.monotonic()
        with tempfile.TemporaryFile() as err:
            proc=begin()
            try:
                for batch in range(mib*16):
                    writes=[]
                    for j in range(64):
                        n=batch*64+j
                        k=f"channel:{n if j%5 else int(rng.random()**4*(n+1)):08}"
                        writes.append(dict(key=k,value=val(seed+n)))
                        state[k]=seed+n
                        hot.observe(k)
                    send(dict(op="commit",writes=writes),dict(committed=True,lsn=batch+1))
                    k=hot.sample(rng)
                    send(dict(op="get",key=k),dict(value=val(state[k])))
                    if batch%16==0:
                        n=int(k.split(":")[1])
                        keys=[f"channel:{v:08}" for v in range(n,n+4)]
                        end=f"channel:{n+4:08}"
                        send(dict(op="scan",start=k,end=end),dict(rows=[[x,val(state[x])] for x in keys if x in state]))
                    if batch and batch%256==0:
                        send(dict(op="compact"),dict(compacted=True))
                    if batch==mib*8:
                        physical+=stop()
                        proc=begin()
                        send(dict(op="get",key=k),dict(value=val(state[k])))
                physical+=stop()
            except (OSError,ValueError,TimeoutError,subprocess.TimeoutExpired) as error:
                t.events.append(dict(workload="failed",detail=str(error)))
                return
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        elapsed=time.monotonic()-tick
        peaks=execute(name,["cat","/sys/fs/cgroup/memory.peak"])
    metrics=dict(throughput=len(times)/elapsed,p99=sorted(times)[math.ceil(.99*len(times))-1],
                 write_amplification=physical/(mib*1048576))
    t.events.append(dict(workload="complete",mib=mib,seed=seed,seconds=elapsed,raw=metrics,peak=peaks["stdout"]))
    for key,value in metrics.items():
        rate=value if key=="throughput" else 1/value if value else 0
        t.items[key]=[fraction(rate,ANCHORS[key])]
