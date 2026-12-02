"""Measure a checked mixed workload from outside the engine cgroup."""
import base64
import json
import math
import os
from .managed import docker_run, docker_exec
from pathlib import Path
import random
import selectors
import subprocess
import tempfile
import time
import uuid
from contextlib import contextmanager, nullcontext
from .meter import write_bytes
from .probes import same
from .public.workloads import ZipfKeys,batches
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
def load_volume(image, parent):
    if os.environ.get("C6_MANAGED_DOCKER") == "1":
        with tempfile.TemporaryDirectory(prefix="harbor-load-",dir=parent) as path:
            yield path
        return
    volume="harbor-perf-"+uuid.uuid4().hex
    subprocess.run(["docker","volume","create",volume],check=True,stdout=subprocess.DEVNULL)
    try:
        subprocess.run(docker_run(["docker","run","--rm","--network","none","--cap-drop","ALL","-v",volume+":/perf"],image,["chmod","1777","/perf"]),check=True)
        yield volume
    finally:
        subprocess.run(["docker","volume","rm",volume],check=True,stdout=subprocess.DEVNULL)

def exchange(process,request,deadline):
    packet=json.dumps(request,separators=(",",":")).encode()+b"\n"
    sent=0
    response=bytearray()
    with selectors.DefaultSelector() as poll:
        for stream,operation in ((process.stdout,selectors.EVENT_READ),(process.stdin,selectors.EVENT_WRITE)):
            os.set_blocking(stream.fileno(),False)
            poll.register(stream,operation)
        while True:
            ready=poll.select(max(0,deadline-time.monotonic()))
            if not ready or time.monotonic()>deadline:
                raise TimeoutError("engine response deadline")
            for key,mask in ready:
                if mask==selectors.EVENT_WRITE:
                    sent+=os.write(key.fd,packet[sent:sent+65536])
                    if sent==len(packet):
                        poll.unregister(key.fileobj)
                else:
                    chunk=os.read(key.fd,65536)
                    if not chunk:
                        raise ValueError("engine closed its response stream")
                    response.extend(chunk)
                    if len(response)>1<<20:
                        raise ValueError("response exceeds size bound")
                    if b"\n" in response:
                        line,tail=response.split(b"\n",1)
                        if tail.strip() or sent!=len(packet):
                            raise ValueError("out-of-order response")
                        return json.loads(line)

def measure(t,image,mib=300,seed=17217,*,mixed=False,linux=False,calibration=None):
    rng=random.Random(seed)
    start=time.monotonic()
    deadline=start+(max(900, 4 * calibration["seconds"]) if calibration else 3600 if linux else 900)
    times=[]
    state={}
    hot=ZipfKeys()
    physical=0
    lifetimes=[]
    def val(n,size):
        return base64.b64encode(random.Random(n).randbytes(size*3//4)).decode()
    store = nullcontext(None) if t.cases else load_volume(image,t.root.parent)
    with store as volume, container(t.root/"snapshots/8",image,memory="64m",writable=(),
            mounts=[(t.area/"target","/eval/target","ro")] if t.cases else [(t.area,"/eval","ro"),(volume,"/perf","rw")],
            private_dirs=("/perf",) if t.cases else ()) as name:
        if linux:
            from .linux_timing import anchors, memory
        def begin():
            if linux:
                return subprocess.Popen(docker_exec(name,["/usr/local/bin/harbor-linux-timer",
                    "/eval/target/release/harbor-store","/perf/load"]),stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=err)
            return subprocess.Popen(["docker","exec","-i",name,"sh","-c",'echo $$ > /tmp/engine.pid; exec /eval/target/release/harbor-store /perf/load'],
                                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
        def send(request,expected):
            tick=time.monotonic()
            if not same(exchange(proc,request,deadline),expected):
                raise ValueError("load response mismatch")
            times.append(time.monotonic()-tick)
        def stop():
            if linux:
                proc.stdin.close()
                if proc.wait(timeout=6):
                    raise ValueError("Engine failed during shutdown")
                err.seek(0)
                try:
                    receipt=json.loads(err.read())
                    if any(type(receipt[k]) is not int or receipt[k]<0 for k in
                           ("user_us","system_us","output_blocks")):
                        raise ValueError("negative resource counter")
                except (KeyError,ValueError) as exc:
                    raise RuntimeError("Invalid Linux kernel timing receipt") from exc
                err.seek(0)
                err.truncate()
                lifetimes.append(receipt)
                return receipt["output_blocks"] * 512
            try:
                physical_bytes=write_bytes(name,image)
            except RuntimeError:
                events=execute(name,["cat","/sys/fs/cgroup/memory.events"])
                counts=dict(line.split() for line in events["stdout"].splitlines())
                if int(counts.get("oom_kill",0)):
                    raise ValueError("Engine was killed by the memory cgroup")
                raise
            proc.stdin.close()
            if proc.wait(timeout=6):
                raise ValueError("Engine failed during shutdown")
            return physical_bytes
        tick=time.monotonic()
        with tempfile.TemporaryFile() as err:
            proc=begin()
            try:
                sequence=0
                for batch,(size,first,dispatch) in enumerate(batches(mib,mixed)):
                    writes=[]
                    for j in range(64):
                        n=sequence
                        sequence+=1
                        k=f"channel:{n if j%5 else int(rng.random()**4*(n+1)):08}"
                        writes.append(dict(key=k,value=val(seed+n,size)))
                        state[k]=(seed+n,size)
                        hot.observe(k)
                    send(dict(op="commit",writes=writes),dict(committed=True,lsn=batch+1))
                    k=hot.sample(rng)
                    send(dict(op="get",key=k),dict(value=val(*state[k])))
                    if batch%16==0:
                        n=int(k.split(":")[1])
                        keys=[f"channel:{v:08}" for v in range(n,n+4)]
                        end=f"channel:{n+4:08}"
                        send(dict(op="scan",start=k,end=end),dict(rows=[[x,val(*state[x])] for x in keys if x in state]))
                    if first and dispatch and dispatch%16==0:
                        send(dict(op="compact"),dict(compacted=True))
                    if first and dispatch==mib//2:
                        physical+=stop()
                        proc=begin()
                        send(dict(op="get",key=k),dict(value=val(*state[k])))
                physical+=stop()
            except (OSError,ValueError,RecursionError,TimeoutError,subprocess.TimeoutExpired) as error:
                if linux:
                    peak,events=memory(name)
                    t.events.append(dict(workload="failed",detail=str(error),completed_operations=len(times),
                                         engine_exit=proc.poll(),memory_events=events,peak=peak))
                    return
                mem_events=execute(name,["cat","/sys/fs/cgroup/memory.events"])
                peak=execute(name,["cat","/sys/fs/cgroup/memory.peak"])
                t.events.append(dict(workload="failed",detail=str(error),completed_operations=len(times),
                                     engine_exit=proc.poll(),memory_events=mem_events["stdout"],peak=peak["stdout"]))
                return
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        elapsed=time.monotonic()-tick
        peak=memory(name)[0] if linux else execute(name,["cat","/sys/fs/cgroup/memory.peak"])["stdout"]
    metrics=dict(throughput=len(times)/elapsed,p99=sorted(times)[math.ceil(.99*len(times))-1],
                 write_amplification=physical/(mib*1048576))
    t.events.append(dict(workload="complete",shape="regional-mixed" if mixed else "uniform",unique_keys=len(state),values=sequence,mib=mib,seed=seed,seconds=elapsed,raw=metrics,peak=peak))
    if linux:
        t.events[-1].update(kernel_receipts=lifetimes, operations=len(times))
        if not calibration:
            return
    for key,value in metrics.items():
        rate=value if key=="throughput" else 1/value if value else 0
        t.items[key]=[fraction(rate,anchors(key,calibration["raw"][key]) if linux else ANCHORS[key])]
