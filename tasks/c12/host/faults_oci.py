"""Measure D3 with allocator faults and deep expression trials in offline OCI."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .functional_oci import stage_rebuild
from .oci import ROLE_UID,config
from .rebuild import rebuild

WRAPPED=("malloc","calloc","realloc","aligned_alloc","posix_memalign","_Znwm","_Znam",
         "_ZnwmRKSt9nothrow_t","_ZnamRKSt9nothrow_t",
         *(prefix+op for prefix in ("PyMem_","PyMem_Raw","PyObject_") for op in ("Malloc","Calloc","Realloc")))
DEPTHS=(5000,7500,10000)
GROUPS=("differentiate","substitute","expand")


def assess(trial):
    observations=[]
    for group in GROUPS:
        control=trial(group,0)
        valid=(control.get("status")=="completed" and control.get("correct") is True
               and control.get("recovered") is True and control.get("fired") is False
               and type(control.get("calls")) is int and control["calls"]>0)
        points=(1, (control["calls"]+1)//2,control["calls"]) if valid else ()
        for position in range(3):
            nth=points[position] if valid else None
            value=trial(group,nth) if valid else None
            passed=valid and (value.get("fired") is True and value.get("exception")=="MemoryError"
                              and value.get("recovered") is True)
            observations.append({"operation":group,"ordinal":nth,"control":control,
                                 "outcome":value,"passed":bool(passed)})
    for n in DEPTHS:
        result=trial("depth",n)
        observations.append({"operation":"depth","depth":n,"outcome":result,
                             "passed":result.get("passed") is True and result.get("status")=="completed"})
    return {"oom_depth_pass":sum(v["passed"] for v in observations)/len(observations),
            "observations":observations}


def copy_verifier_file(source, destination):
    shutil.copyfile(source, destination)
    destination.chmod(0o644)


def run(runtime,image,db,sid,out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    here=Path(__file__).parent
    with TemporaryDirectory() as tmp:
        bundle=Path(tmp)
        bundle.chmod(0o711)
        root=bundle/"rootfs"
        subprocess.run(["cp","-a","--reflink=auto",image,root],check=True)
        work=bundle/"tool-build"
        work.mkdir()
        os.chown(work,ROLE_UID["verifier"],ROLE_UID["verifier"])
        copy_verifier_file(here/"fault_allocator.cpp",work/"fault_allocator.cpp")
        args=[runtime,"--cgroup-manager=disabled","--root",str(bundle/"state")]
        def execute(argv,mounts,timeout):
            cfg=config("verifier",root,argv,mounts,address_limit=4<<30)
            cfg["process"]["rlimits"].append({"type":"RLIMIT_FSIZE","soft":1<<20,"hard":1<<20})
            (bundle/"config.json").write_text(json.dumps(cfg))
            name="c12-fault-"+uuid4().hex
            with (bundle/"stdout").open("wb") as stdout, (bundle/"stderr").open("wb") as stderr:
                try:
                    code=subprocess.run([*args,"run","--bundle",bundle,name],stdout=stdout,stderr=stderr,
                                        timeout=timeout).returncode
                except subprocess.TimeoutExpired:
                    subprocess.run([*args,"delete","--force",name],capture_output=True,timeout=15)
                    return {"status":"timeout"}
            if code:
                return {"status":"process_error","returncode":code,
                        "stderr":(bundle/"stderr").read_text(errors="replace")[-1024:]}
            return {"status":"ok","output":(bundle/"stdout").read_text(errors="replace")}
        compile_cmd=("cd /workspace/build && c++ -std=c++20 -O2 -Wall -Werror -fPIC -shared "
                     "$(python3-config --includes) fault_allocator.cpp $(python3-config --embed --ldflags) "
                     "-Wl,-soname,libc12fault.so -o libc12fault.so")
        compiler=execute(["/bin/sh","-ec",compile_cmd],{"/workspace/build":work},60)
        if compiler["status"]!="ok":
            raise RuntimeError(compiler)
        target=root/"opt/c12-fault"
        target.mkdir()
        target.chmod(0o755)
        copy_verifier_file(work/"libc12fault.so",target/"libc12fault.so")
        built=rebuild(runtime,root,db,sid,out/"compiled",instrument="fault")
        if not built["build_ok"]:
            return {"status":"instrumented_build_failed","build":built}
        source=stage_rebuild(bundle,db,sid,out/"compiled",built["artifacts"])
        for f in ("fault_worker.py","import_trap.py"):
            copy_verifier_file(here/f,target/f)
        def trial(group,n):
            argv=["/usr/bin/python3","-I","-S","/opt/c12-fault/fault_worker.py",group,str(n)]
            result=execute(argv,{"/workspace/submission":source},45)
            if result["status"]!="ok":
                return result
            try:
                observed=json.loads(result["output"])
                if not isinstance(observed,dict):
                    raise ValueError()
                return observed
            except ValueError:
                return {"status":"invalid_worker_output"}
        return {"status":"measured","instrumented_artifacts":built["instrumented_artifacts"],**assess(trial)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    p.add_argument("image",type=Path)
    p.add_argument("database",type=Path)
    p.add_argument("submission_id")
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=run(a.runtime,a.image,a.database,a.submission_id,a.output)
    (a.output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
