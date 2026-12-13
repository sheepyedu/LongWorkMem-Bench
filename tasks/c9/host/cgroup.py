"""Own one aggregate Linux cgroup for a trial. Observation and grading run outside it."""
from .runtime_images import image
from contextlib import contextmanager, ExitStack
import fcntl
from hashlib import sha256
from pathlib import Path
from tempfile import gettempdir
import json
import os
import re

CONTROL = r"""
from pathlib import Path
import errno,json,os,re,sys
op,name=sys.argv[1:]
assert re.fullmatch(r"archcourt(?:-ac[0-9a-f]{12}|[a-z0-9]{1,24}\.slice)",name)
group=Path("/control")/name
if op=="vacant":
    if not group.exists():
        print(json.dumps({"resident_bytes":0,"after_reclaim_bytes":0,"reclaim":"new slice"}))
    else:
        if dict(x.split() for x in (group/"cgroup.events").read_text().splitlines())["populated"]!="0":
            raise RuntimeError("the benchmark slice already has a running workload")
        counter=group/"memory.current"
        before=int(counter.read_text())
        current=before
        reason="empty"
        reclaim=group/"memory.reclaim"
        # Only this installation's empty slice is touched. Cgroup counters and
        # kernel-pinned pages remain visible; they are not subtracted from P4.
        if before and not reclaim.exists():reason="kernel reclaim unavailable"
        elif before:
            reason="requested"
            for _ in range(3):
                try:reclaim.write_text(str(current))
                except OSError as e:
                    if e.errno!=errno.EAGAIN:raise
                    reason="partially reclaimable"
                remaining=int(counter.read_text())
                if remaining>=current or remaining==0:break
                current=remaining
        print(json.dumps({"resident_bytes":before,"after_reclaim_bytes":int(counter.read_text()),"reclaim":reason}))
elif op in ("create","configure-slice"):
    if op=="create":group.mkdir()
    try:
        for key,value in [("cpu.max","200000 100000"),("memory.max",str(512*2**20)),("memory.swap.max","0")]:
            (group/key).write_text(value)
        (group/"cgroup.subtree_control").write_text("+memory +cpu +io +cpuset")
    except BaseException:
        if op=="create":group.rmdir()
        raise
elif op=="read":
    def kv(path):
        return dict(line.split() for line in path.read_text().splitlines())
    def writes(path):
        counts={"wbytes":0,"wios":0}
        for line in (path/"io.stat").read_text().splitlines():
            for field in line.split()[1:]:
                key,value=field.split("=",1)
                if key in counts:counts[key]+=int(value)
        return counts
    leaves={}
    resources={}
    for item in group.iterdir():
        if not item.is_dir():continue
        match=re.fullmatch(r"(?:docker-)?([0-9a-f]{64})(?:\.scope)?",item.name)
        if match:
            leaves[match[1]]=(item/"cpuset.cpus.effective").read_text().strip()
            resource=writes(item)
            resource["cpu_usage_usec"]=int(kv(item/"cpu.stat")["usage_usec"])
            resources[match[1]]=resource
    totals=writes(group)
    cpu=kv(group/"cpu.stat")
    def pressure(base):
        result={}
        for kind in ("cpu","io","memory"):
            path=base/(kind+".pressure") if base==group else base/kind
            if path.exists():
                result[kind]={row.split()[0]:int(row.split("total=")[1]) for row in path.read_text().splitlines()}
        return result
    print(json.dumps({"member_cpus":leaves,"member_usage":resources,"write_operations":totals["wios"],"current":int((group/"memory.current").read_text()),"peak":int((group/"memory.peak").read_text()),
        "limit":int((group/"memory.max").read_text()),"swap":int((group/"memory.swap.current").read_text()),
        "swap_limit":int((group/"memory.swap.max").read_text()),"cpu_max":(group/"cpu.max").read_text().strip(),
        "oom_kill":int(kv(group/"memory.events")["oom_kill"]),
        "write_bytes":totals["wbytes"],
        "cpu_usage_usec":int(cpu["usage_usec"]),"cpu_throttled_usec":int(cpu["throttled_usec"]),
        "group_stall_usec":pressure(group),"guest_stall_usec":pressure(Path("/proc/pressure"))}))
elif op=="remove":
    group.rmdir()
else:raise ValueError(op)
"""


@contextmanager
def installation_lease(engine,slice_name,directory=None):
    # The daemon's reservation container owns the slice. Serialize local clients
    # before creating that container, including two unscored mixed-release checks.
    identity=sha256((engine+"\0"+slice_name).encode()).hexdigest()
    path=Path(directory or gettempdir())/("archcourt-slice-"+identity+".lock")
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


class Envelope:
    def __init__(self, cluster):
        self.cluster=cluster
        self.name="archcourt-"+cluster.id
        self.systemd=False
        self.keeper=None
        self.slice_lease=None
        self.empty_slice=None

    @property
    def parent(self):
        return self.name if self.systemd else "/"+self.name

    def control(self,action):
        mode="ro" if action=="read" else "rw"
        result=self.cluster.docker("run","--rm","--network","none","--privileged","--cgroupns","host",
            "-v",f"/sys/fs/cgroup:/control:{mode}",image("python"),"python","-c",CONTROL,action,self.name)
        return json.loads(result.stdout) if action in ("read","vacant") else None

    def settle_members(self):
        if self.keeper:
            self.cluster.docker("stop","--time","1",self.keeper)
        roles=(*self.cluster.names,"cache")
        members=self.cluster.docker("inspect","--format","{{.Id}}",*(self.cluster.id+"-"+role for role in roles))
        self.role_members=dict(zip(roles,members.stdout.splitlines(),strict=True))
        expected={cid:"0-1" for cid in self.role_members.values()}
        state=self.control("read")
        if len(expected)!=len(roles) or state["member_cpus"]!=expected:
            raise RuntimeError("running service membership differs from the observed cgroup")
        if (state["cpu_max"],state["limit"],state["swap_limit"])!=("200000 100000",512*2**20,0):
            raise RuntimeError("aggregate limits changed while starting the service fleet")

    def invoke(self,action):
        if action=="create":
            profile=self.cluster.docker("info","--format","{{.CgroupVersion}} {{.CgroupDriver}}").stdout.strip()
            if profile=="2 cgroupfs":
                return self.control("create")
            if profile!="2 systemd":
                raise RuntimeError("ArchCourt requires cgroup v2 on this measurement host: "+profile)
            # Docker creates a systemd slice on the first attached process. One
            # installation slice is reused. An exclusively named stopped container
            # reserves it throughout the entire run, including recovery and rollback.
            self.systemd=True
            self.name=os.environ.get("ARCHCOURT_SYSTEMD_SLICE","archcourtbench.slice")
            if not re.fullmatch(r"archcourt[a-z0-9]{1,24}\.slice",self.name):
                raise ValueError("invalid dedicated ArchCourt slice name")
            token=self.name[:-6]+"-reservation"
            engine=self.cluster.docker("info","--format","{{.ID}}").stdout.strip()
            if not engine:raise RuntimeError("missing Docker identity for the bounded fleet")
            with ExitStack() as lease:
                lease.enter_context(installation_lease(engine,self.name))
                owned=self.cluster.docker("create","--name",token,"--label","archcourt.run="+self.cluster.id,
                                          "--cgroup-parent",self.name,"--network","none","--read-only","--cap-drop","ALL",
                                          image("python"),"sleep","infinity").stdout.strip()
                self.keeper=owned
                try:
                    self.empty_slice=self.control("vacant")
                    self.cluster.docker("start",owned)
                    self.control("configure-slice")
                except BaseException:
                    self.cluster.docker("rm","-f",owned,check=False)
                    self.keeper=None
                    raise
                self.slice_lease=lease.pop_all()
            return
        if action=="remove" and self.systemd:
            try:
                if self.keeper:self.cluster.docker("rm","-f",self.keeper);self.keeper=None
            finally:
                if self.slice_lease:
                    self.slice_lease.close()
                    self.slice_lease=None
            return
        return self.control(action)
