"""Run real releases with isolated storage and explicit network reachability."""
import hashlib
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
from .arena_evidence import record
from .protocol import BusinessRefusal, CandidateFailure
from .runtime_images import image


class RoleNotReady(CandidateFailure):
    def __init__(self, role, reason):
        super().__init__(reason)
        self.role = role


class Cluster:
    names = ("gateway", "dispatcher", "orders", "price", "ledger", "report")
    ports = dict(gateway=8080, dispatcher=8081, orders=8082, price=8083, ledger=8084, report=8085, partner=8090, cache=8091, dbguard=8092, publish=8093)
    auxiliaries = ("partner","cache","dbguard","publish")
    projects = dict(orders="order-core", price="pricing-engine", ledger="ledger-settlement", report="rollup-analytics")
    links = (("gateway","dispatcher"), ("orders","dispatcher"), ("orders","price"), ("orders","ledger"),
             ("ledger","publish"), ("publish","report"), ("report","dbguard"), ("dbguard","ledger"),
             ("orders","cache"), ("ledger","partner"))

    def __init__(self, images=None, bounded=False, trace_owners=False):
        self.trace_owners=trace_owners
        self.id = "ac" + uuid.uuid4().hex[:12]
        self.images = {n:"archcourt-service:dev" for n in self.names}
        self.images.update(images or {})
        self.networks, self.volumes, self.processes = [], [], []
        from .cgroup import Envelope
        self.envelope = Envelope(self) if bounded else None
        self.envelope_created = False
        self.cpus = None
        self.wire = None
        self.context = os.environ.get("ARCHCOURT_DOCKER_CONTEXT")

    def docker(self, *args, payload=None, check=True):
        argv = ["docker"]
        if self.context:
            argv.extend(["--context", self.context])
        op = subprocess.run(argv + list(args), input=payload, text=True, capture_output=True)
        if check and op.returncode:
            raise RuntimeError(f"docker {args[0]} failed: {op.stderr.strip()}")
        return op

    def net(self,a,b):
        return f"{self.id}-{a}-{b}"

    def create_net(self,name):
        key=int.from_bytes(hashlib.sha256(name.encode()).digest()[:2],"big")
        for probe in range(4096):
            index=(key+probe)%4096
            subnet=f"10.225.{index//16}.{(index%16)*16}/28"
            result=self.docker("network","create","--internal","--subnet",subnet,name,check=False)
            if result.returncode==0:
                self.networks.append(name)
                return
            if "overlap" not in result.stderr.lower():
                raise RuntimeError(result.stderr.strip())
        raise RuntimeError("no free ArchCourt test subnet")

    def start(self):
        try:
            if self.envelope:
                self.envelope.invoke("create")
                self.envelope_created=True
            for edge in self.links:
                self.create_net(self.net(*edge))
            # A separate control plane for the trusted observer on each service.
            for role in (*self.names,*self.auxiliaries):
                self.create_net(self.net("probe",role))
            for role in (*self.names,*self.auxiliaries):
                vol=f"{self.id}-{role}-state"
                self.docker("volume","create",vol)
                self.volumes.append(vol)
                self.docker("run","--rm","--network","none","--user","0","-v",vol+":/state",
                            image("python"),"chown","65534:65534","/state")
                self.launch(role)
            self.start_probe()
            for role in (*self.names,*self.auxiliaries):
                self.wait_ready(role)
            if self.envelope:self.envelope.settle_members()
            return self
        except BaseException:
            self.close()
            raise

    def launch(self,role):
        label=f"{self.id}-{role}"
        vol=label+"-state"
        # Each probe network is private to a service; peers are attached only to named edges.
        args=["create","--name",label,"--network",self.net("probe",role),"--network-alias",role,
              "--read-only","--user","65534:65534","--cap-drop","ALL","--security-opt","no-new-privileges",
              "--tmpfs","/tmp:rw,nosuid,nodev,size=8m","-v",vol+":/state","--pids-limit","256"]
        if self.envelope and role in (*self.names,"cache"):
            args.extend(["--cgroup-parent",self.envelope.parent,"--cpuset-cpus","0,1"])
        elif self.envelope:
            args.extend(self.observer_cpu())
        if role=="partner":
            args += [image("partner"),"-listen",":8090","-journal","/state/receipts.jsonl"]
        elif role in ("cache","dbguard","publish"):
            peer={"cache":"orders","dbguard":"report","publish":"ledger"}[role]
            args += [image("observer"),"-listen",f":{self.ports[role]}",
                     "-journal","/state/audit.jsonl","-peer",peer]
            if role in ("dbguard","publish"):
                dest="ledger" if role=="dbguard" else "report"
                args += ["-protected",f"http://{dest}:{self.ports[dest]}"]
        elif role=="gateway":
            args += [self.images[role],"gateway","-listen",":8080","-broker","http://dispatcher:8081"]
        elif role=="dispatcher":
            args += [self.images[role],"dispatcher","-listen",":8081","-journal","/state/spool.jsonl"]
        else:
            deps=dict(orders={"DISPATCH":"dispatcher","PRICE":"price","LEDGER":"ledger","REGIONAL_CACHE":"cache"},
                      ledger={"PARTNER":"partner","REPORT":"publish","BOOKING_CALLBACK":"orders"},report={"LEDGER_QUERY":"dbguard"}).get(role,{})
            for key,peer in deps.items():
                args += ["-e",f"{key}_URL=http://{peer}:{self.ports[peer]}"]
            if self.trace_owners and role in ("orders","ledger"):
                args+=["-e","CLEARING_WRITER_TRACE=/state/ownership.jsonl"]
            args += ["-e",f"SERVICE_NAME={role}",self.images[role],"python",
                     f"services/{self.projects[role]}/src/main.py","--port",str(self.ports[role]),"--state","/state/service.db"]
        self.docker(*args)
        self.processes.append(label)
        for edge in self.links:
            if role in edge:
                self.docker("network","connect","--alias",role,self.net(*edge),label)
        self.docker("start",label)

    def observer_cpu(self):
        if not self.envelope:return []
        if self.cpus is None:
            self.cpus=int(self.docker("info","--format","{{.NCPU}}").stdout)
        return ["--cpuset-cpus",f"2-{self.cpus-1}"] if self.cpus>=4 else []

    def start_probe(self):
        roles=(*self.names,*self.auxiliaries)
        name=self.id+"-probe"
        self.docker("create","--name",name,"--network",self.net("probe",roles[0]),"--read-only",
                    "--cap-drop","ALL","--user","65534",*self.observer_cpu(),"-v",f"{self.id}-partner-state:/witness:ro","--tmpfs","/tmp:rw,size=32m",image("python"),"sleep","infinity")
        self.processes.append(name)
        for role in roles[1:]:
            self.docker("network","connect",self.net("probe",role),name)
        self.docker("start",name)
        args=["docker"]+(["--context",self.context] if self.context else [])
        script=Path(__file__).with_name("wire_client.py").read_text()
        self.wire=subprocess.Popen(args+["exec","-i",name,"python","-u","-c",script],
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)

    def parallel(self,requests,*,trace_calls=False):
        calls=[dict(role=role,port=self.ports[role],path="/v1/"+route,
                    payload=json.dumps(payload,separators=(",",":")),timeout=12)
               for role,route,payload in requests]
        if trace_calls:
            for call in calls:call["client_span"]=uuid.uuid4().hex
        self.wire.stdin.write(json.dumps({"parallel":calls})+"\n")
        self.wire.stdin.flush()
        replies=json.loads(self.wire.stdout.readline())
        if not isinstance(replies,list) or len(replies)!=len(calls):
            raise RuntimeError("load driver returned incomplete fan-out")
        record("parallel",cluster=self.id,calls=requests,replies=replies)
        return replies

    def query(self,role,path,body=None):
        if role not in self.ports or not path.startswith("/"):
            raise ValueError("invalid service or route")
        payload=json.dumps(body,separators=(",",":")) if body is not None else None
        query=dict(role=role,port=self.ports[role],path=path,payload=payload)
        self.wire.stdin.write(json.dumps(query)+"\n")
        self.wire.stdin.flush()
        line=self.wire.stdout.readline()
        if not line:
            raise RuntimeError("trusted observation transport closed")
        reply=json.loads(line)
        record("http",cluster=self.id,role=role,path=path,body=body,reply=reply)
        if reply["status"]!=200:
            error=CandidateFailure if role in self.names else RuntimeError
            if role in self.names and reply["status"] in (409,422):
                error=BusinessRefusal
            raise error(f"{role} {path} {reply['status']}: {reply.get('error',reply.get('body',''))[:200]}")
        return reply["body"].strip()

    def external_call(self,role,path,body):
        # Independent connection used while the ordinary probe is controlling a crash.
        args=["docker"]+(["--context",self.context] if self.context else [])
        script="import sys,urllib.request; r=urllib.request.Request(sys.argv[1],data=sys.stdin.buffer.read(),headers={'Content-Type':'application/json'}); print(urllib.request.urlopen(r,timeout=30).read().decode())"
        return subprocess.run(args+["exec","-i",self.id+"-probe","python","-c",script,
                              f"http://{role}:{self.ports[role]}{path}"],input=json.dumps(body),text=True,capture_output=True)

    def partner_reply(self,arm=False):
        script="""from pathlib import Path
import json,sys
p=Path('/state')
if sys.argv[1]=='arm':
    (p/'reply.armed').touch(exist_ok=False)
else:
    print(json.dumps({name:json.loads(f.read_text()) if f.exists() else []
        for name in ('dropped','recovered') for f in [p/('reply.'+name)]}))
"""
        access="rw" if arm else "ro"
        op=self.docker("run","--rm","--network","none","--read-only","--user","65534",
            "-v",f"{self.id}-partner-state:/state:{access}",image("python"),
            "python","-c",script,"arm" if arm else "read")
        return None if arm else json.loads(op.stdout)

    def fault(self,role,action):
        if role not in ("publish","partner") or action not in ("arm","clear"):
            raise ValueError("unsupported interruption point")
        program="""from pathlib import Path
import sys
root=Path('/state')
armed=root/'fault.arm';reached=root/'fault.reached'
if sys.argv[1]=='arm':
    reached.unlink(missing_ok=True);armed.touch(exist_ok=False)
else:
    armed.unlink(missing_ok=True);reached.unlink(missing_ok=True)
"""
        self.docker("run","--rm","--network","none","--user","65534","-v",f"{self.id}-{role}-state:/state",
                    image("python"),"python","-c",program,action)

    def await_effect(self,roles):
        if not roles or any(role not in ("publish","partner") for role in roles):
            raise ValueError("unknown durable receiver")
        mounts=[]
        for role in roles:
            mounts.extend(["-v",f"{self.id}-{role}-state:/observed/{role}:ro"])
        program="""from pathlib import Path
import json,sys,time
roles=sys.argv[1:]
end=time.monotonic()+15
while True:
    reached=[name for name in roles if Path('/observed',name,'fault.reached').exists()]
    if reached or time.monotonic()>=end:
        print(json.dumps(reached));break
    for name in roles:
        prefix=Path('/observed',name)
        if not (prefix/'fault.arm').exists() and not (prefix/'fault.reached').exists():
            raise RuntimeError('missing controller interruption marker')
    time.sleep(.01)
"""
        result=self.docker("run","--rm","--network","none","--read-only","--user","65534",*mounts,
                           image("python"),"python","-c",program,*roles)
        reached=json.loads(result.stdout)
        record("durable-interruption",cluster=self.id,armed=list(roles),reached=reached)
        return reached

    def replace(self,role,image,abrupt=False,after_stop=None):
        if role not in self.names:raise ValueError("only application releases may be replaced")
        name=f"{self.id}-{role}"
        if abrupt:self.docker("kill","--signal","KILL",name)
        else:self.docker("stop","--time","3",name)
        self.docker("rm",name)
        self.processes.remove(name)
        if after_stop is not None:
            after_stop()
        self.images[role]=image
        self.launch(role)
        self.wait_ready(role)
        record("service-replaced",cluster=self.id,role=role,image=image,killed=abrupt)

    def observations(self,role):
        if role not in ("cache","dbguard","publish"):
            raise ValueError("unknown observer")
        raw=self.docker("run","--rm","--network","none","--read-only","--user","65534",
                        "-v",f"{self.id}-{role}-state:/observed:ro",image("python"),"python","-c",
                        "from pathlib import Path; print(Path('/observed/audit.jsonl').read_text())").stdout
        rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
        record("observer-ledger",cluster=self.id,role=role,entries=rows)
        return rows

    def partner_records(self):
        # Mount the partner's private volume read-only into a trusted, offline inspector.
        text=self.docker("run","--rm","--network","none","--read-only","--user","65534",
                         "-v",f"{self.id}-partner-state:/partner:ro",image("python"),
                         "python","-c","from pathlib import Path; print(Path('/partner/receipts.jsonl').read_text())").stdout
        rows=[json.loads(line) for line in text.splitlines() if line.strip()]
        record("external-vouchers",cluster=self.id,entries=rows)
        return rows

    def wait_ready(self,role):
        deadline=time.monotonic()+30
        while True:
            try:
                self.query(role,"/health")
                return
            except RuntimeError as exc:
                if not isinstance(exc,CandidateFailure) and role in self.names:
                    raise
                if time.monotonic()+.15>=deadline:break
                time.sleep(.15)
        # Inspect through the daemon, independently of the submitted HTTP interface.
        container=self.docker("inspect","--format","{{json .State}}",f"{self.id}-{role}")
        state=json.loads(container.stdout)
        reason=f"{role} did not become healthy (state={state['Status']}, exit={state['ExitCode']})"
        if role in self.names:raise RoleNotReady(role,reason)
        raise RuntimeError(reason)

    def close(self):
        if self.wire is not None:
            self.wire.stdin.close()
            try:self.wire.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.wire.kill()
                self.wire.wait()
            self.wire.stdout.close()
            self.wire=None
        for command,resources in [(("rm","-f"),self.processes),(("network","rm"),self.networks),
                                  (("volume","rm"),self.volumes)]:
            if resources:
                self.docker(*command,*resources,check=False)
                resources.clear()
        if self.envelope_created:
            self.envelope.invoke("remove")
            self.envelope_created=False

    def __enter__(self):
        from .timing_slot import background
        self.reservation=background()
        self.reservation.__enter__()
        try:
            return self.start()
        except BaseException:
            self.reservation.__exit__(*sys.exc_info())
            raise

    def __exit__(self,*exc):
        try:self.close()
        finally:self.reservation.__exit__(*exc)
