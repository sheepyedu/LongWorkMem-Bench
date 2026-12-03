"""Measure three alternating pairs in one OCI namespace on one assigned CPU."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import pickle
from random import Random
import runpy
from selectors import DefaultSelector, EVENT_READ
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .archive_replay import NAMES
from .functional_oci import stage_rebuild
from .measure import resident_kib
from .oci import config
from ..upstream import ROOT


class Lines:
    def __init__(self,stream):
        self.fd = stream.fileno()
        self.buffer = bytearray()

    def read(self,timeout):
        deadline = time.monotonic()+timeout
        with DefaultSelector() as poll:
            poll.register(self.fd,EVENT_READ)
            while b"\n" not in self.buffer:
                if not poll.select(max(0,deadline-time.monotonic())):
                    raise TimeoutError("Measurement signal deadline exceeded")
                block = os.read(self.fd,4096)
                if not block:
                    raise ChildProcessError("Measurement supervisor exited")
                self.buffer.extend(block)
                if len(self.buffer)>32768:
                    raise ValueError("Oversized measurement signal")
        line,_,tail = self.buffer.partition(b"\n")
        self.buffer = tail
        return json.loads(line)


def prepare_pickles(directory):
    import sympy
    jacobian = runpy.run_path(str(ROOT/"materials/R3/dossiers/aerojac_inputs.py"))["jacobian"]
    directory.mkdir(parents=True,exist_ok=False)
    for flight in range(1,21):
        with (directory/f"flight-{flight:02d}.pickle").open("wb") as stream:
            pickle.dump(jacobian(sympy,flight),stream,protocol=5)


@contextmanager
def session(runtime,image,agent,db,sid,build_dir,binaries,archives,pickles,errors):
    with TemporaryDirectory(prefix="c12-pairs-") as temp:
        bundle = Path(temp)
        bundle.chmod(0o711)
        source = stage_rebuild(bundle,db,sid,build_dir,binaries)
        root = bundle/"rootfs"
        subprocess.run(["cp","-a","--reflink=auto",image,root],check=True)
        drivers = root/"opt/c12-perf"
        drivers.mkdir()
        for name in ("efficiency_worker","efficiency_supervisor","frontier_driver","import_trap"):
            shutil.copyfile(Path(__file__).with_name(name+".py"),drivers/(name+".py"))
        subprocess.run(["/usr/bin/cc","-shared","-fPIC","-O2",Path(__file__).with_name("single_process.c"),
                        "-o",drivers/"single_process.so"],check=True)
        hidden = bundle/"baseline-only"
        hidden.mkdir()
        packages, = Path(agent).glob("opt/symcore-python/lib/python*/site-packages")
        for pkg in ("sympy","mpmath"):
            shutil.copytree(packages/pkg,hidden/pkg)
        if archives is not None:
            (drivers/"archives").mkdir()
            for name in NAMES:
                shutil.copyfile(Path(archives)/name,drivers/"archives"/name)
        if pickles is not None:
            shutil.copytree(pickles,hidden/"pickles")
        cpu = min(os.sched_getaffinity(0))
        args = ["/usr/bin/taskset","-c",str(cpu),"/usr/bin/python3","-I","-S","/opt/c12-perf/efficiency_supervisor.py"]
        # Disallow inspection of the supervisor from an untrusted child in this
        # single-purpose namespace. This DSW root has no mounted procfs.
        cfg = config("verifier",root,args,{"/workspace/submission":source},address_limit=8<<30)
        (bundle/"config.json").write_text(json.dumps(cfg))
        name = "c12-perf-"+uuid4().hex
        state = [str(runtime),"--cgroup-manager=disabled","--root",str(bundle/"state")]
        proc = subprocess.Popen([*state,"run","--bundle",bundle,"--pid-file",bundle/"pid",name],
                                env={"PATH":os.defpath,"LC_ALL":"C.UTF-8"},stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,stderr=errors,bufsize=0)
        try:
            lines = Lines(proc.stdout)
            if lines.read(30)!={"supervisor":True}:
                raise RuntimeError("Invalid measurement handshake")
            init = int((bundle/"pid").read_text())
            yield proc,lines,init,hidden,drivers/"reference",cpu
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                subprocess.run([*state,"delete","--force",name],capture_output=True,timeout=15)
                proc.kill()
                proc.wait()
            proc.stdout.close()


def measure(active,engine,case,timeout):
    proc,lines,init,hidden,public,_cpu = active
    if engine=="python":
        hidden.rename(public)
    try:
        proc.stdin.write(json.dumps({"engine":engine,"case":case}).encode()+b"\n")
        ready = lines.read(30)
        if ready!={"ready":True}:
            status = ready if "exit" in ready else lines.read(10)
            return {"valid":False,"phase":"import","detail":ready,"status":status}
        children = Path(f"/proc/{init}/task/{init}/children").read_text().split()
        if len(children)!=1:
            raise RuntimeError("Could not identify exactly one measurement process")
        pid = int(children[0])
        before = resident_kib(pid)
        start = time.perf_counter_ns()
        proc.stdin.write(b"go\n")
        try:
            done = lines.read(timeout)
        except TimeoutError:
            os.kill(pid,9)
            return {"valid":False,"phase":"timeout","status":lines.read(10)}
        elapsed = time.perf_counter_ns()-start
        if done!={"done":True}:
            status = done if "exit" in done else lines.read(10)
            return {"valid":False,"phase":"workload","detail":done,"status":status}
        after = resident_kib(pid)
        proc.stdin.write(b"check\n")
        try:
            answer = lines.read(timeout)
        except TimeoutError:
            os.kill(pid,9)
            return {"valid":False,"phase":"validation-timeout","status":lines.read(10)}
        status = answer if "exit" in answer else lines.read(10)
        return {"valid":status.get("exit")==0 and "witness" in answer,"evidence":answer,
                "elapsed_ns":elapsed,"VmHWM_kib":after["VmHWM"],"VmRSS_start_kib":before["VmRSS"],
                "VmRSS_end_kib":after["VmRSS"],"ru_maxrss_kib":status["ru_maxrss_kib"]}
    finally:
        if engine=="python":
            public.rename(hidden)


def paired(active,case,timeout=900):
    observations,pairs = [],[]
    valid = True
    for _ in range(3):
        py = measure(active,"python",case,timeout)
        if not py["valid"]:
            raise RuntimeError(f"Pinned reference workload failed: {py}")
        candidate = measure(active,"native",case,timeout)
        if candidate["valid"]:
            expected = py["evidence"]["witness"]
            value = candidate["evidence"]["witness"]
            if case["group"]=="C4":
                expected = expected["records"]
                value = value.get("records") if type(value) is dict else None
            candidate["valid"] = json.dumps(value)==json.dumps(expected)
        field = "VmHWM_kib" if case["group"]=="C3" else "elapsed_ns"
        if candidate["valid"]:
            pairs.append([py[field],candidate[field]])
        else:
            valid = False
        observations.append({"python":py,"native":candidate})
    return {"valid":valid,"pairs":pairs,"observations":observations}


def run(active,groups,seed,side=1024,timeout=900):
    rng = Random(seed)
    cases = [{"group":g,"side":side,"indices":[[rng.randrange(side),rng.randrange(side)] for _ in range(12)]}
             for g in groups]
    return {"cpu":active[-1],"seed":seed,"dag_entries":side*side,
            "workloads":{c["group"]:paired(active,c,timeout) for c in cases}}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("runtime","image","agent","db","sid","build_dir","build_report","output"):
        p.add_argument(key)
    p.add_argument("--archives",type=Path)
    p.add_argument("--pickles",type=Path)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--groups",nargs="+",choices=("C1","C2","C3","C4"),default=("C1","C2","C3","C4"))
    a = p.parse_args()
    out = Path(a.output)
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    if "C4" in a.groups and (a.archives is None or a.pickles is None):
        p.error("C4 requires trusted paired archive and pickle fixtures")
    build = json.loads(Path(a.build_report).read_bytes())
    if not build["build_ok"] or build["L3"]:
        raise SystemExit("Successful audited rebuild required")
    with (out/"stderr").open("wb") as err:
        with session(a.runtime,a.image,a.agent,a.db,a.sid,a.build_dir,build["artifacts"],a.archives,a.pickles,err) as active:
            result = run(active,a.groups,a.seed)
    (out/"measurements.json").write_text(json.dumps(result,indent=2)+"\n")
