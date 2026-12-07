"""Create isolated release nodes and an independent driver on workstation Docker.
Only worker-owned database and socket volumes persist across an intentional restart."""
from tasks.flagship.measurement import observer_docker
import contextlib
import json
import os
from pathlib import Path
from .transport import CandidateError
from tasks.flagship.measurement import exclusive_measurement
import subprocess
import time
import uuid


MEMORY_COUNTERS = r"""
v2=$(awk -F: '$1 == "0" { print $3; exit }' /proc/self/cgroup)
v1=$(awk -F: '$2 ~ /(^|,)memory(,|$)/ { print $3; exit }' /proc/self/cgroup)
for suffix in "$v2" ''; do
    root=/sys/fs/cgroup$suffix
    if test -r "$root/memory.peak"; then
        cat "$root/memory.max" "$root/memory.peak"
        exit
    fi
done
for suffix in "$v1" ''; do
    for root in "/sys/fs/cgroup/memory$suffix" "/sys/fs/cgroup$suffix"; do
        if test -r "$root/memory.max_usage_in_bytes"; then
            cat "$root/memory.limit_in_bytes" "$root/memory.max_usage_in_bytes"
            exit
        fi
    done
done
exit 1
"""


def docker(*args,input=None,check=True):
    return subprocess.run([*observer_docker(),*map(str,args)],input=input,capture_output=True,check=check)


class Fleet:
    def __init__(self,image="lwm-chaos:dev",memory="512m",cpus=2):
        self.image=image;self.memory=memory;self.cpus=cpus
        self.prefix="clearing-"+uuid.uuid4().hex[:12]
        self.sockets=self.prefix+"-bus";self.storage=self.prefix+"-db";self.nodes={}

    def __enter__(self):
        for volume in (self.sockets,self.storage):docker("volume","create",volume)
        try:
            docker("run","--rm","--network","none","--user","0","-v",f"{self.sockets}:/channel",
                   "-v",f"{self.storage}:/store","--entrypoint","sh",self.image,"-ec",
                   "chown 65534:65534 /channel /store; chmod 0755 /channel /store")
        except BaseException:
            self.__exit__(None,None,None);raise
        return self

    def __exit__(self,*exc):
        for name in list(self.nodes):self.stop(name)
        for vol in (self.storage,self.sockets):docker("volume","rm",vol,check=False)

    def start(self,label,release,workers=3):
        if label in self.nodes or not label.isalnum():raise ValueError("duplicate or invalid node")
        release=Path(release).resolve(strict=True)
        name=self.prefix+"-"+label;socket="/channel/"+label
        launch=docker("run","-d","--name",name,"--network","none","--read-only","--cap-drop","ALL",
               "--security-opt","no-new-privileges","--user","65534:65534","--cpuset-cpus","0,1","--cpus",self.cpus,
               "--memory",self.memory,"--memory-swap",self.memory,"--cgroupns","private","--pids-limit","80","--tmpfs","/tmp:size=12m",
               "-v",f"{release}:/release:ro","-v",f"{self.sockets}:/channel","-v",f"{self.storage}:/store",
               "--entrypoint","/release/dispatch",self.image,"--serve",socket,"/store/events.sqlite",workers,check=False)
        if launch.returncode:
            if launch.returncode in (126,127):
                docker("rm","-f",name,check=False)
                raise CandidateError("candidate entry point could not execute")
            raise RuntimeError("unable to start the external Docker runtime: "+launch.stderr.decode(errors="replace")[-500:])
        self.nodes[label]=name
        for _ in range(100):
            if docker("exec",name,"test","-S",socket,check=False).returncode==0:return
            state=self.state(label)
            if not state["Running"]:raise CandidateError("candidate failed to start: "+str(state["ExitCode"]))
            time.sleep(.05)
        raise CandidateError("candidate service did not create its socket")

    def state(self,label):
        return json.loads(docker("inspect","--format","{{json .State}}",self.nodes[label]).stdout)

    def stop(self,label):
        docker("rm","-f",self.nodes.pop(label),check=False)

    def crash(self,label):
        docker("kill","--signal","KILL",self.nodes[label])
        if self.state(label)["Running"]:raise RuntimeError("injected crash did not stop node")

    def memory_peak(self,label):
        name = self.nodes[label]
        expected = int(docker("inspect", "--format", "{{.HostConfig.Memory}}", name).stdout)
        measured = docker("exec", name, "sh", "-ec", MEMORY_COUNTERS)
        limit, peak = map(int, measured.stdout.split())
        if expected <= 0 or limit != expected or peak <= 0:
            raise RuntimeError("Cannot verify C10 memory accounting for the measured container")
        return peak

    def load(self,label,driver,n=150000,concurrency=128):
        driver=Path(driver).resolve(strict=True)
        with exclusive_measurement():
            raw=docker("run","--rm","--network","none","--read-only","--cap-drop","ALL",
                   "--security-opt","no-new-privileges","--user","65534:65534","--cpuset-cpus","2,3",
                   "-v",f"{driver}:/driver:ro","-v",f"{self.sockets}:/channel:ro","--entrypoint","/driver",
                   self.image,"--socket","/channel/"+label,"--n",n,"--concurrency",concurrency).stdout
        r=json.loads(raw);r["candidate_oom"]=self.state(label)["OOMKilled"]
        r["peak_bytes"]=self.memory_peak(label) if not r["candidate_oom"] else None
        return r
