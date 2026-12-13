"""Run guard builds and process-level RSS observations in the offline verification role."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from .build import artifacts, rebuilt, run, source_tree
from .candidate import resident
from .oci import config
from .rootfs import clone_rootfs
from .runtime import writable

HERE=Path(__file__).parent
ALLOCATORS=("malloc","calloc","realloc","aligned_alloc","posix_memalign","_Znwm","_Znam",
            "_ZnwmRKSt9nothrow_t","_ZnamRKSt9nothrow_t",
            *(p+q for p in ("PyMem_","PyMem_Raw","PyObject_") for q in ("Malloc","Calloc","Realloc")))


def staged_artifacts(dest,records,build):
    source_tree(dest,records)
    for file in artifacts(build):
        out=dest/"build"/file.relative_to(build)
        out.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(file,out)


def inputs():
    from .history import plugin_cases
    from .workloads import functional_cases,lineage_cases,optimization_cases
    from tasks.c13.public.scope import PASSES
    groups=functional_cases()
    jobs=[("parse",c) for c in groups[:96]]
    jobs.extend(("optimize",c) for c in list(optimization_cases())[:20])
    probe=list(optimization_cases())[0]
    jobs.extend(("optimize",{**probe,"rules":[rule]}) for rule in PASSES)
    jobs.extend(("callback",c) for c in plugin_cases())
    jobs.extend(("lineage",c) for c in list(lineage_cases())[:30])
    return jobs


def put_workers(directory):
    for name in ("sanitize_worker.py","query_worker.py","fault_worker.py","worker_output.py"):
        shutil.copyfile(HERE/name,directory/name)
    (directory/"inputs.json").write_text(json.dumps(inputs()))


def prepare_harness(runtime,root,base,mode):
    directory=root/"opt/c13-safety"
    directory.mkdir()
    put_workers(directory)
    work=writable(base/"harness-build","verifier")
    if mode=="fault":
        shutil.copyfile(HERE/"fault_allocator.cpp",work/"fault_allocator.cpp")
        argv=("c++ -std=c++20 -O2 -fPIC -shared $(python3-config --includes) fault_allocator.cpp "
              "$(python3-config --embed --ldflags) -Wl,-soname,libc13fault.so -o libc13fault.so")
        name="libc13fault.so"
    else:
        shutil.copyfile(HERE/"sanitizer_main.c",work/"main.c")
        thread="-DC13_ASAN_PTHREAD -pthread" if mode=="address,undefined" else ""
        argv=f"gcc -g -O1 {thread} -fsanitize={mode} $(python3-config --includes) main.c $(python3-config --embed --ldflags) -o interpreter"
        name="interpreter"
    p=run(runtime,root,"verifier",["/bin/sh","-ec","cd /workspace/build && "+argv],
          {"/workspace/build":work},fresh=False)
    if p.returncode:
        raise RuntimeError("Trusted instrumentation compiler failed: "+p.stderr.decode(errors="replace")[-1500:])
    shutil.copy2(work/name,directory/name)
    return directory


def instrumented_call(runtime,root,source,argv,base,out,*,shadow=False):
    cfg=config("verifier",root,argv,{"/workspace/submission":source},address_limit=8<<30)
    if shadow:
        cfg["process"]["rlimits"]=[v for v in cfg["process"]["rlimits"] if v["type"]!="RLIMIT_AS"]
    (base/"config.json").write_text(json.dumps(cfg))
    name="c13-instrument-"+uuid4().hex
    runner=[str(runtime),"--cgroup-manager=disabled","--root",str(base/"state")]
    pidfile=base/"job.pid"
    pidfile.unlink(missing_ok=True)
    peak=0
    with out.with_suffix(".out").open("wb") as stdout,out.with_suffix(".err").open("wb") as stderr:
        p=subprocess.Popen([*runner,"run","--bundle",str(base),"--pid-file",str(pidfile),name],stdout=stdout,stderr=stderr)
        try:
            deadline=time.monotonic()+240
            while p.poll() is None:
                try:
                    peak=max(peak,resident(int(pidfile.read_text()))["VmHWM"])
                except (FileNotFoundError,ValueError,KeyError,ProcessLookupError):
                    pass
                if peak>4<<30 or time.monotonic()>deadline:
                    return {"status":"resource_limit","peak":peak}
                time.sleep(.03)
        finally:
            if p.poll() is None:
                subprocess.run([*runner,"delete","--force",name],capture_output=True,timeout=15)
                p.kill()
                p.wait()
    stderr=out.with_suffix(".err").read_text(errors="replace")
    try:
        data=json.loads(out.with_suffix(".out").read_bytes())
    except (ValueError,RecursionError):
        data={}
    if any(s in stderr for s in ("ReserveShadowMemoryRange failed","unexpected memory mapping","Shadow memory range interleaves",
                                "LeakSanitizer has encountered a fatal error","ThreadSanitizer: CHECK failed")):
        raise RuntimeError("Instrumentation environment failed: "+str(out.with_suffix(".err")))
    return {"status":"executed","returncode":p.returncode,"peak":peak,
            "result":data if isinstance(data,dict) else {}}


def instrumented(runtime,image,records,out,mode):
    out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="c13-safety-") as tmp:
        base=Path(tmp)
        base.chmod(0o711)
        root=base/"rootfs"
        clone_rootfs(image,root)
        prepare_harness(runtime,root,base,mode)
        fault=mode=="fault"
        link=None if not fault else (" ".join("-Wl,--wrap="+s for s in ALLOCATORS) +
                                     " -Wl,--no-as-needed -L/opt/c13-safety -Wl,-rpath,/opt/c13-safety -lc13fault -Wl,--as-needed")
        with rebuilt(runtime,root,records,"R5",sanitizer=None if fault else mode,link_options=link) as (mounts,build):
            (out/"build.json").write_text(json.dumps(build,indent=2))
            if not mounts:
                return 0.,{"status":"instrumented_build_failed"}
            core=mounts["/workspace/build"]/"libsqlglot_c.so"
            symbols=subprocess.check_output(["nm","-D",core],text=True)
            markers={"fault":("__wrap_",),"thread":("__tsan_",),"address,undefined":("__asan_init","__ubsan_")}
            if not all(k in symbols for k in markers[mode]):
                return 0.,{"status":"instrumentation_absent"}
            src=base/"source"
            staged_artifacts(src,records,mounts["/workspace/build"])
            if fault:
                return fault_cases(runtime,root,src,base,out)
            argv=["/opt/c13-safety/interpreter","-I","-S","/opt/c13-safety/sanitize_worker.py"]
            observation=instrumented_call(runtime,root,src,argv+(["--threads"] if mode=="thread" else []),base,out/"sample",shadow=True)
            report=observation.get("result",{})
            log=(out/"sample.err").read_text(errors="replace")
            if (observation.get("returncode") in (-11,139) or "AddressSanitizer:DEADLYSIGNAL" in log or
                "ERROR: AddressSanitizer" in log or not report.get("completed")):
                return 0.,observation
            if mode=="thread":
                # A race is classified benign only after a host review of its complete report.
                ok="WARNING: ThreadSanitizer" not in log and not observation["returncode"] and report.get("threads")==[1500]*4
                return float(ok),observation
            minor=set()
            for line in log.splitlines():
                if "runtime error:" in line:
                    if not re.search(r"signed integer overflow|left shift of negative value",line):
                        return 0.,observation
                    minor.add(line.partition("runtime error:")[0])
            completed,expected=report.get("completed"),report.get("expected")
            if type(completed) is not int or type(expected) is not int or not 0<completed<=expected:
                return 0.,observation
            coverage=completed/expected
            quality=(1,.75,.625,.5)[len(minor)] if len(minor)<=3 else 0.
            return quality*coverage if observation["returncode"]==0 else 0.,observation


def fault_cases(runtime,root,src,base,out):
    rows=[]
    def trial(op,n):
        argv=["python3","-I","-S","/opt/c13-safety/fault_worker.py",op,str(n)]
        response=instrumented_call(runtime,root,src,argv,base,out/f"{op}-{n}")
        return response.get("result",{})
    for op in ("parse","optimize","emit"):
        control=trial(op,0)
        count=control.get("calls",0)
        if type(count) is not int or count<0:
            count=0
        for n in (1,1+count//2,max(1,count)):
            result=trial(op,n) if count>0 and control.get("recovered") else {}
            ok=result.get("fired") and result.get("status") in ("MemoryError","ParseError") and result.get("recovered")
            rows.append({"op":op,"nth":n,"control":control,"result":result,"passed":bool(ok)})
    for op in ("depth_paren","depth_query"):
        result=trial(op,2000)
        rows.append({"op":op,"depth":2000,"result":result,"passed":bool(result.get("recovered") and result.get("safe"))})
    return sum(r["passed"] for r in rows)/len(rows),rows


def steady(call,memory):
    c={"sql":"SELECT depot,SUM(units) AS moved FROM shipments GROUP BY depot",
       "schema":{"shipments":{"depot":"INT","units":"INT"}}}
    try:
        call("steady",{**c,"iterations":2000},60)
        samples=[memory()]
        for _ in range(20):
            r=call("steady",{**c,"iterations":5000},90)
            if not isinstance(r,dict) or type(r.get("ru_maxrss")) is not int or r["ru_maxrss"]<0:
                return 1.,{"completed":0,"failed":True}
            samples.append({**memory(),"ru_maxrss":r["ru_maxrss"]})
        drift=max(abs(row["VmRSS"]/samples[0]["VmRSS"]-1) for row in samples[1:])
        return drift,{"completed":100000,"warmup":2000,"samples":samples}
    except (ValueError,TypeError,TimeoutError,ChildProcessError):
        return 1.,{"completed":0,"failed":True}
