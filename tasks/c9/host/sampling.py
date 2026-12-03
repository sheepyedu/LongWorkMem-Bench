"""Sample memory directly from the trial's cgroup; sampling does not launch a container per tick."""
from pathlib import Path
import json
import signal
import time

def program():
    running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop)
    file=Path("/sample/memory.current")
    print("ready",flush=True)
    while running:
        anon=int(dict(x.split() for x in Path("/sample/memory.stat").read_text().splitlines())["anon"])
        print(json.dumps([time.monotonic(),int(file.read_text()),anon]),flush=True)
        time.sleep(.25)


class MemorySampler:
    def __init__(self,c):
        self.c=c;self.name=c.id+"-ram";self.samples=[]
    def __enter__(self):
        from .runtime_images import image
        c=self.c
        c.docker("run","-d","--name",self.name,"--network","none","--cap-drop","ALL","--read-only",
                 *c.observer_cpu(),"-v",f"/sys/fs/cgroup/{c.envelope.name}:/sample:ro",image("python"),
                 "python","-u","-c",Path(__file__).read_text()+"\nprogram()")
        return self

    def __exit__(self,*exc):
        c=self.c
        try:
            c.docker("stop","--time","2",self.name)
            lines=c.docker("logs",self.name).stdout.splitlines()
            if not lines or lines[0]!="ready":raise RuntimeError("memory sampling unavailable")
            self.samples=[json.loads(s) for s in lines[1:]]
        finally:c.docker("rm","-f",self.name,check=False)
