"""Check native allocation reachability with LSan in a disconnected local CPU guest."""
import json
from pathlib import Path
import shutil

from .build import artifacts
from .lsan_vm import copy_runtime, run
from .safety import put_workers

EXTENSIONS={"_ctypes","_decimal","_json","_random","_bisect","_opcode","_struct","binascii",
            "math","cmath","_sha2","_blake2","zlib","select","fcntl","_posixsubprocess",
            "_queue","_contextvars","array","unicodedata","mmap","resource","_typing"}


def workload_report(log):
    prefix = "C13-WORKLOAD "
    rows = [line.removeprefix(prefix) for line in log.splitlines() if line.startswith(prefix)]
    if len(rows)!=1:
        return None
    try:
        report=json.loads(rows[0])
    except (ValueError,RecursionError):
        return None
    if not isinstance(report,dict):
        return None
    completed,expected=report.get("completed"),report.get("expected")
    if type(completed) is int and type(expected) is int and 0<=completed<=expected and expected>0:
        return report
    return None


def measure(runtime,image,toolroot,kernel,records,build,output):
    image=Path(image)
    def stage(tree):
        helpers=tree/"opt/sanitize"
        put_workers(helpers)
        stdlib,=[p for p in (image/"usr/lib").glob("python3.*") if (p/"encodings").is_dir()]
        lib=tree/"usr/lib"/stdlib.name
        for source in stdlib.rglob("*.py"):
            rel=source.relative_to(stdlib)
            if source.is_symlink() or any(p in {"test","tests","dist-packages","site-packages"} or p.startswith("config-") for p in rel.parts):
                continue
            dest=lib/rel
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(source,dest)
        shared=[]
        dyn=lib/"lib-dynload"
        dyn.mkdir()
        for source in (stdlib/"lib-dynload").glob("*.so"):
            if source.name.partition(".")[0] in EXTENSIONS:
                dest=dyn/source.name
                shutil.copyfile(source,dest)
                shared.append(dest)
        root=tree/"workspace/submission"
        for name,data in records.items():
            if name=="manifest.json" or name.endswith(".py"):
                dest=root/name
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(data)
        for source in artifacts(build):
            dest=root/"build"/source.relative_to(build)
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(source,dest)
            shared.append(dest)
        copy_runtime(tree,image,shared)
    machine=run(runtime,image,Path(toolroot),Path(kernel),output,add_submission=stage)
    jobs=machine["jobs"]
    control=jobs["interpreter"]
    if control["exit"]!=0 or json.loads(control["log"])!={"interpreter_control":True}:
        raise RuntimeError("Guest interpreter control failed")
    sample=jobs["submission"]
    log=sample["log"]
    if "has encountered a fatal error" in log:
        raise RuntimeError("Guest LSan runtime unavailable")
    if "ERROR: LeakSanitizer: detected memory leaks" in log and sample["exit"]==23:
        return False,{"detected":True,"exit":23}
    if sample["exit"]!=0:
        return False,{"detected":None,"exit":sample["exit"]}
    report=workload_report(log)
    if report is None:
        return False,{"detected":None,"exit":sample["exit"],"error":"invalid_workload_result"}
    return report.get("completed",0)>0,{"detected":False,"coverage":report}
