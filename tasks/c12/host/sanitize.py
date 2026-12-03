"""Run sanitized rebuilds apart from the ordinary, audited release binary."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from . import calculus,core,ffi,matrices,polynomials
from .functional_oci import stage_rebuild
from .measure import resident_kib
from .oci import ROLE_UID,config
from .rebuild import rebuild
from ..plugins import stage_plugins


def workloads(mode,seed):
    if mode=="thread":
        return [{"group":"threads","case":{"count":1000,"point":n}} for n in (3,7,11)]
    subsets = (("core",core),("polys",polynomials),("series",calculus),("matrices",matrices))
    batches = {name:list(module.cases(seed))+list(module.cases(seed,True)) for name,module in subsets}
    rows = []
    for i in range(120):
        for name,_ in subsets:
            rows.append({"group":name,"case":batches[name][i%len(batches[name])]})
    rows.extend({"group":"ffi","case":c} for c in ffi.cases(seed))
    return rows


def inspect(stderr,status,report,mode):
    if ("LeakSanitizer has encountered a fatal error" in stderr or
            "FATAL: ThreadSanitizer: unexpected memory mapping" in stderr or
            "Shadow memory range interleaves" in stderr or "ReserveShadowMemoryRange failed" in stderr):
        return {"status":"infrastructure_error"}
    fatal = bool(re.search(r"ERROR: AddressSanitizer|AddressSanitizer:DEADLYSIGNAL",stderr))
    minor = set()
    for line in stderr.splitlines():
        if "runtime error:" in line:
            if re.search(r"signed integer overflow|left shift of negative value",line):
                minor.add(line.split("runtime error:",1)[0])
            else:
                fatal = True
    race = "WARNING: ThreadSanitizer: data race" in stderr
    leak = "ERROR: LeakSanitizer: detected memory leaks" in stderr
    if not report and not any((fatal,race,leak)) and status not in (-11,139):
        return {"status":"workload_error","returncode":status}
    if (not fatal and not race and not leak and status==0 and
            not sum(report.get("completed",{}).values())):
        return {"status":"workload_unavailable","workload":report,"returncode":status}
    return {"status":"measured","fatal_sanitizer":fatal or status in (-11,139),
            "minor_ub":len(minor),"leak":leak,"race":race,"mode":mode,"workload":report,
            "returncode":status}


def run(runtime,image,db,sid,out,mode,seed,*,lsan_toolroot=None,lsan_kernel=None):
    if (lsan_toolroot is None)!=(lsan_kernel is None):
        raise ValueError("Supply both the LSan toolroot and guest kernel")
    if lsan_toolroot is not None and mode!="leak":
        raise ValueError("The guest backend is only for leak detection")
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    if lsan_toolroot is not None:
        from .lsan_submission import run_release
        built = rebuild(runtime,image,db,sid,out/"compiled")
        if not built["build_ok"] or built["L3"]:
            return {"status":"release_build_failed","build":built}
        return run_release(runtime,Path(image),Path(lsan_toolroot),Path(lsan_kernel),db,sid,
                           out/"compiled",built,out/"guest",seed)
    built = rebuild(runtime,image,db,sid,out/"compiled",instrument=mode)
    if not built["build_ok"] or not built["instrumented_core"]:
        return {"status":"instrumented_build_failed","build":built}
    with TemporaryDirectory() as temp:
        bundle = Path(temp)
        bundle.chmod(0o711)
        source = stage_rebuild(bundle,db,sid,out/"compiled",built["artifacts"])
        root = bundle/"rootfs"
        subprocess.run(["cp","-a","--reflink=auto",image,root],check=True)
        drivers = root/"opt/sanitize"
        drivers.mkdir()
        here = Path(__file__).parent
        for name in ("sanitize_worker","core_worker","poly_worker","calculus_worker","matrix_worker",
                     "plugin_worker","stability_worker","import_trap"):
            shutil.copyfile(here/(name+".py"),drivers/(name+".py"))
        stage_plugins(drivers/"legacy_plugins")
        (drivers/"inputs.json").write_text(json.dumps(workloads(mode,seed)))
        work = bundle/"work"
        work.mkdir()
        os.chown(work,ROLE_UID["verifier"],ROLE_UID["verifier"])
        shutil.copyfile(here/"sanitizer_main.c",work/"main.c")
        runner = [str(runtime),"--cgroup-manager=disabled","--root",str(bundle/"state")]
        harness_flags = "-DC12_ASAN_PTHREAD -pthread" if mode=="address,undefined" else ""
        compile_code = ("cd /workspace/build && gcc -O1 -g "+harness_flags+" -fsanitize="+mode+
                        " $(python3-config --includes) main.c $(python3-config --embed --ldflags) -o harness")
        cfg = config("verifier",root,["/bin/sh","-ec",compile_code],{"/workspace/build":work},address_limit=4<<30)
        (bundle/"config.json").write_text(json.dumps(cfg))
        subprocess.run([*runner,"run","--bundle",bundle,"c12-compile-"+uuid4().hex],check=True,timeout=90)
        shutil.copy2(work/"harness",drivers/"python-instrumented")
        argv = ["/opt/sanitize/python-instrumented","-I","-S","/opt/sanitize/sanitize_worker.py"]
        cfg = config("verifier",root,argv,{"/workspace/submission":source},address_limit=4<<30)
        cfg["process"]["rlimits"] = [v for v in cfg["process"]["rlimits"] if v["type"]!="RLIMIT_AS"]
        (bundle/"config.json").write_text(json.dumps(cfg))
        name = "c12-sanitize-"+uuid4().hex
        pidfile = bundle/"pid"
        peak = 0
        with (out/"stderr").open("wb") as err,(out/"stdout").open("wb") as stdout:
            proc = subprocess.Popen([*runner,"run","--bundle",bundle,"--pid-file",pidfile,name],
                                    stdout=stdout,stderr=err,env={"PATH":os.defpath,"LC_ALL":"C.UTF-8"})
            try:
                end = time.monotonic()+600
                while proc.poll() is None:
                    if pidfile.is_file():
                        try:
                            usage = resident_kib(int(pidfile.read_text()))
                            peak = max(peak,usage["VmHWM"])
                        except (FileNotFoundError,ProcessLookupError,ValueError):
                            pass
                    if time.monotonic()>end or peak>4*1024*1024:
                        return {"status":"resource_limit","peak_kib":peak}
                    time.sleep(.02)
            finally:
                if proc.poll() is None:
                    subprocess.run([*runner,"delete","--force",name],capture_output=True,timeout=15)
                    proc.kill()
                    proc.wait()
        try:
            report = json.loads((out/"stdout").read_bytes())
        except (ValueError,UnicodeError):
            report = {}
        result = inspect((out/"stderr").read_text(errors="replace"),proc.returncode,report,mode)
        return {**result,"peak_kib":peak,"instrumented_artifacts":built["instrumented_artifacts"]}


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("address,undefined","thread","leak"))
    for key in ("runtime","image","db","sid","output"):
        p.add_argument(key)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--lsan-toolroot",type=Path)
    p.add_argument("--lsan-kernel",type=Path)
    a = p.parse_args()
    print(json.dumps(run(a.runtime,a.image,a.db,a.sid,Path(a.output),a.mode,a.seed,
                         lsan_toolroot=a.lsan_toolroot,lsan_kernel=a.lsan_kernel),indent=2))
