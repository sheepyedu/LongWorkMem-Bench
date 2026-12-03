"""Operate the existing booking and publication endpoints during rolling changes."""
import json
import subprocess
from .runtime_images import image

WORKER = """
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Thread, Event
import json,sys,time

stop=Event()
def cash():
    clients={}
    epoch=125000
    with Path("/tmp/archcourt-window-cash.jsonl").open("x",buffering=1) as stream:
        while not stop.is_set():
            epoch+=5
            for role,port,route,params in [
                ("orders",8082,"pump",{"now":epoch,"limit":64}),
                ("ledger",8084,"publish",{"limit":64})]:
                before=time.monotonic_ns()
                conn=clients.get(role)
                if conn is None:
                    conn=clients[role]=HTTPConnection(role,port,timeout=1)
                try:
                    conn.request("POST","/v1/"+route,json.dumps(params),{"Content-Type":"application/json"})
                    response=conn.getresponse()
                    body=response.read(65537)
                    if len(body)>65536:raise ValueError("oversize drain reply")
                    observation={"status":response.status,"body":body.decode(errors="replace")}
                except (OSError,HTTPException,ValueError) as exc:
                    conn.close()
                    clients.pop(role,None)
                    observation={"error":type(exc).__name__}
                stream.write(json.dumps({"role":role,"start":before,"end":time.monotonic_ns(),**observation})+"\\n")
            stop.wait(.09)
    for conn in clients.values():conn.close()

start=time.monotonic()
thread=Thread(target=cash)
thread.start()
print("ready",flush=True)
try:
    for line in sys.stdin:
        if line.strip()!="tick":raise ValueError("unexpected observer clock query")
        print(time.monotonic_ns(),flush=True)
finally:
    stop.set()
    thread.join(4)
"""


class SettlementTraffic:
    def __init__(self, cluster):
        self.cluster=cluster
        self.process=None
        self.windows={}

    def __enter__(self):
        prefix=["docker"]+(["--context",self.cluster.context] if self.cluster.context else [])
        self.process=subprocess.Popen(prefix+["exec","-i",self.cluster.id+"-probe","python","-u","-c",WORKER],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        if self.process.stdout.readline().strip()!="ready":
            self.__exit__(None,None,None)
            raise RuntimeError("continuous settlement observer failed to initialize")
        return self

    def tick(self):
        self.process.stdin.write("tick\n")
        self.process.stdin.flush()
        stamp=self.process.stdout.readline().strip()
        if not stamp.isdecimal():raise RuntimeError("missing Linux settlement clock")
        return int(stamp)

    def begin(self,name):
        self.windows[name]=[self.tick(),None]

    def end(self,name):
        self.windows[name][1]=self.tick()

    def __exit__(self,*exc):
        self.process.stdin.close()
        try:code=self.process.wait(timeout=7)
        except subprocess.TimeoutExpired:
            self.process.kill();self.process.wait()
            if not exc[0]:raise RuntimeError("continuous settlement observer did not stop")
            return
        finally:self.process.stdout.close()
        if code and not exc[0]:raise RuntimeError("continuous settlement observer failed")

    def observations(self):
        c=self.cluster
        nominal=c.docker("exec",c.id+"-probe","cat","/tmp/archcourt-window-cash.jsonl").stdout
        source="from pathlib import Path;p=Path('/ledger/signing-times.jsonl');print(p.read_text() if p.exists() else '')"
        marks=c.docker("run","--rm","--network","none","--read-only","--user","65534",
                       "-v",c.id+"-partner-state:/ledger:ro",image("python"),"python","-c",source)
        return [json.loads(s) for s in nominal.splitlines() if s], [json.loads(s) for s in marks.stdout.splitlines() if s]


def phase_witnesses(rows, windows, signatures):
    groups={}
    for phase,order,receipt,error in rows:
        if receipt is not None and error is None:groups.setdefault(phase,set()).add(receipt)
    observations={}
    for phase,(first,last) in windows.items():
        if first is None or last is None or last<first:
            raise ValueError("incomplete transition window")
        valid=groups.get(phase,set())
        matches=[(key,entry["at_ns"]) for entry in signatures if first<=entry["at_ns"]<=last
                 for key in entry["keys"] if key in valid]
        observations[phase]={"start_ns":first,"end_ns":last,"signed_in_window":matches,"admitted_in_phase":len(valid)}
    return observations
