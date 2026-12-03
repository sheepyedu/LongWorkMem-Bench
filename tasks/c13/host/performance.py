"""Alternating fresh interpreters in a single offline OCI container, sharing CPU affinity."""
import base64
import fcntl
from contextlib import contextmanager
import io
import json
import math
import os
from pathlib import Path
from selectors import DefaultSelector,EVENT_READ
import shutil
import stat
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED,ZipFile

from tasks.c13.materials import production_report
from tasks.c13.workstation import release
from .build import artifacts,source_tree
from .candidate import resident
from .oci import config
from .rootfs import clone_rootfs
from .oracle import cache_inputs

ARCHIVE_ITERATIONS=600


def baseline_zip():
    data=io.BytesIO()
    with ZipFile(data,"w",ZIP_DEFLATED) as z:
        for name,value in release(1).items():
            if name.startswith("sqlglot_baseline/") and name.endswith(".py"):
                z.writestr(name,value)
        for r in (2,4):
            name=f"inbox/R{r}/warehouse_policy.py"
            z.writestr(name,release(r)[name])
    return base64.b64encode(data.getvalue()).decode("ascii")


def read_reply(proc,timeout):
    with DefaultSelector() as events:
        events.register(proc.stdout,EVENT_READ)
        if not events.select(timeout):
            raise TimeoutError("Benchmark phase timed out")
        line=proc.stdout.readline(4096)
        if not line:
            raise ChildProcessError("Benchmark process exited")
        return json.loads(line)


@contextmanager
def session(runtime,template,records,build,frozen,log):
    cpu=min(os.sched_getaffinity(0))
    path=f"/tmp/c13-cpu-{os.geteuid()}-{cpu}.lock"
    lock=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(lock,"rb") as lease:
        info=os.fstat(lease.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid():
            raise ValueError("Unsafe CPU lease")
        fcntl.flock(lease,fcntl.LOCK_EX)
        with _session(runtime,template,records,build,frozen,log,cpu) as result:
            yield result


@contextmanager
def _session(runtime,template,records,build,frozen,log,cpu):
    with TemporaryDirectory(prefix="c13-pairs-") as tmp:
        base=Path(tmp)
        base.chmod(0o711)
        root=base/"rootfs"
        clone_rootfs(template,root)
        helper=root/"opt/c13-verifier"
        helper.mkdir(parents=True,exist_ok=True)
        for name in ("bench_worker.py","bench_supervisor.py","bench_guard.py","worker_output.py"):
            shutil.copyfile(Path(__file__).with_name(name),helper/name)
        if frozen:
            shutil.copytree(frozen,helper/"frozen_v1")
        src=base/"source"
        source_tree(src,records)
        for p in artifacts(build):
            dest=src/"build"/p.relative_to(build)
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(p,dest)
        spec=config("verifier",root,["python3","-I","-S","/opt/c13-verifier/bench_supervisor.py",str(cpu)],
                    {"/workspace/submission":src},address_limit=12<<30)
        (base/"config.json").write_text(json.dumps(spec))
        ident="c13-pairs-"+uuid4().hex
        runner=[str(runtime),"--cgroup-manager=disabled","--root",str(base/"state")]
        pidfile=base/"pid"
        cmd=[*runner,"run","--bundle",str(base),"--pid-file",str(pidfile),ident]
        with open(log,"wb") as errors:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,start_new_session=True)
            try:
                if read_reply(proc,30)!={"ready":True,"affinity":[cpu]}:
                    raise RuntimeError("Invalid pair supervisor")
                pid=int(pidfile.read_text())
                if os.sched_getaffinity(pid)!={cpu}:
                    raise RuntimeError("Benchmark supervisor CPU affinity mismatch")
                refs=baseline_zip()
                def measure(mode,case):
                    data={"implementation":mode,**case}
                    if mode=="python":
                        data["baseline"]=refs
                    proc.stdin.write(json.dumps(data,separators=(",",":")).encode()+b"\n")
                    proc.stdin.flush()
                    result=read_reply(proc,300)
                    children=Path(f"/proc/{pid}/task/{pid}/children").read_text().split()
                    if "failed" not in result and len(children)!=1:
                        raise RuntimeError("Unexpected benchmark child count")
                    if "failed" not in result:
                        worker=int(children[0])
                        if os.sched_getaffinity(worker)!={cpu}:
                            raise RuntimeError("Benchmark worker CPU affinity mismatch")
                        result.update(resident(worker),affinity_cpu=cpu)
                    proc.stdin.write(b"release\n");proc.stdin.flush()
                    if read_reply(proc,30)!={"released":True}:
                        raise RuntimeError("Benchmark phase did not release")
                    return result
                yield measure,cpu
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    subprocess.run([*runner,"delete","--force",ident],capture_output=True,timeout=15)
                    proc.kill();proc.wait()
                proc.stdout.close()


def pair(measure,case,*,first="python",second="native",second_case=None,metric="elapsed_ns"):
    rows=[]
    for _ in range(3):
        a=measure(first,case)
        b=measure(second,second_case or case)
        if "failed" in a and first=="python":
            raise RuntimeError("Reference benchmark failed: "+a["failed"])
        rows.append([a,b])
    if any("failed" in x for row in rows for x in row):
        return 0.,rows
    ratios=[a[metric]/b[metric] for a,b in rows]
    return median(ratios),rows


def fit_alpha(sizes,times):
    if len(sizes)!=5 or len(set(sizes))!=5 or any(t<=0 for t in times):
        raise ValueError("Five distinct positive timing tiers required")
    x=[math.log(v) for v in sizes];y=[math.log(v) for v in times]
    xm=sum(x)/5;ym=sum(y)/5
    return sum((a-xm)*(b-ym) for a,b in zip(x,y))/sum((a-xm)**2 for a in x)


def measure_archives(measure):
    archives=[{"file":name,"read":read,"sql":sql} for name,read,sql in cache_inputs()]
    # Twenty passes through the fixed archive inventory keep p99 from being
    # determined by a single scheduling delay.
    case={"queries":archives,"repetitions":ARCHIVE_ITERATIONS,"mode":"reparse"}
    return pair(measure,case,first="native",second_case={**case,"mode":"cache"},metric="p99_ns")


def measure_all(measure,api,optimizer_admitted):
    from .workloads import SCHEMA,TABLE
    evidence={}
    values={}
    queries=[{"sql":f"SELECT depot, COALESCE(units,{i%11}) AS mass FROM {TABLE} WHERE id BETWEEN {i} AND {i+100} ORDER BY id",
              "read":("duckdb","postgres","sqlite","mysql","bigquery","spark","snowflake","hive")[i%8],
              "write":("duckdb","postgres","spark","sqlite")[i%4]} for i in range(10000)]
    values["C1"],evidence["C1"]=pair(measure,{"mode":"batch","repetitions":10000,"queries":queries})
    sql=f"WITH l AS (SELECT depot,units FROM {TABLE}) SELECT depot,SUM(units) AS moved FROM l GROUP BY depot"
    pipeline=[{"sql":sql,"read":"duckdb","schema":SCHEMA,"column":"moved"}]
    speed,evidence["C2"]=pair(measure,{"mode":"pipeline","repetitions":48,"queries":pipeline})
    values["C2"]=speed if optimizer_admitted else 0.
    sizes=(500,750,1000,1500,2000)
    p99speed=[];latencies=[]
    for n in sizes:
        case={"queries":[{"sql":production_report(n,family),"read":"duckdb"} for family in range(3)],"repetitions":102,"mode":"batch"}
        speed,obs=pair(measure,case,metric="p99_ns")
        p99speed.append(speed)
        latencies.append(median(b["p99_ns"] for _,b in obs) if speed else 0)
        evidence[f"C3_{n}"]=obs
    values["C3"]=[fit_alpha(sizes,latencies) if all(latencies) else 2., min(p99speed)]
    # Retain independent mutable roots, with a unique shipment predicate for every tree.
    # Large projections exercise compact live AST storage instead of per-query Python startup.
    fields=", ".join(f"COALESCE(units,{j})+lots*{j+1} AS measure_{j}" for j in range(16))
    memory_sql=(f"WITH data AS (SELECT id,depot,units,lots FROM {TABLE} WHERE id>=__ROW__) "
                f"SELECT id,depot,{fields} FROM data ORDER BY depot,id")
    nodes=sum(1 for _ in api.parse_one(memory_sql.replace("__ROW__","0"),read="duckdb").walk())
    repeats=(1_000_000+nodes-1)//nodes
    values["C4"],samples=pair(measure,{"queries":[{"sql":memory_sql,"read":"duckdb"}],
                                       "repetitions":repeats,"mode":"memory"},metric="VmHWM")
    evidence["C4"]={"nodes_per_tree":nodes,"trees":repeats,"live_nodes":nodes*repeats,"pairs":samples}
    values["C5"],evidence["C5"]=measure_archives(measure)
    return values,evidence
