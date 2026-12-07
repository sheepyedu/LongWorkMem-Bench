"""Measure one program inside the clean container without shell interpolation."""

import argparse
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
from time import monotonic, sleep


def child_limits():
    resource.setrlimit(resource.RLIMIT_FSIZE, (350 * 1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (256,)*2)
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    resource.setrlimit(resource.RLIMIT_CPU, (600,601))


def execute(root, name, args, timeout, env):
    stdout, stderr = root/(name+".stdout"), root/(name+".stderr")
    started=monotonic()
    timed_out=False
    with stdout.open("wb") as out, stderr.open("wb") as err:
        try:
            active=subprocess.Popen(args,stdout=out,stderr=err,env=env,start_new_session=True,
                                    preexec_fn=child_limits)
        except OSError as error:
            return {"status":"spawn_failed","exit":126,"detail":str(error),"wall":0.,"cpu":0.,"rss":0}
        while True:
            pid,status,usage=os.wait4(active.pid,os.WNOHANG)
            if pid:
                break
            if monotonic()-started>timeout:
                timed_out=True
                try:
                    os.killpg(active.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
                _,status,usage=os.wait4(active.pid,0)
                break
            sleep(.025)
        active.returncode=os.waitstatus_to_exitcode(status)
    code=active.returncode
    cpu=usage.ru_utime+usage.ru_stime
    killed=code in (-signal.SIGXCPU,-signal.SIGKILL)
    exceeded=timed_out or cpu>=600 or killed
    result={"status":"resource_limit" if exceeded else "ok" if code==0 else "failed",
            "exit":124 if exceeded else (code if code>=0 else 128-code),
            "signal": -code if code<0 else None, "wall":monotonic()-started,"cpu":cpu,
            "user":usage.ru_utime,"sys":usage.ru_stime,"rss":1024*usage.ru_maxrss}
    (root/(name+".json")).write_text(json.dumps(result)+"\n")
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("build","run","elf"))
    cli.add_argument("--output",type=Path,default=Path("/output"))
    cli.add_argument("--threads",type=int,default=4,choices=(1,4))
    cli.add_argument("--timeout",type=float,default=150)
    cli.add_argument("--sanitizers",action="store_true")
    cli.add_argument("--profile",action="store_true")
    cli.add_argument("--restart",action="store_true")
    cli.add_argument("--steps",type=int)
    args=cli.parse_args()
    env={**os.environ,"LC_ALL":"C","OMP_PROC_BIND":"close","OMP_PLACES":"cores",
         "OMP_NUM_THREADS":str(args.threads),"OMP_THREAD_LIMIT":str(args.threads),
         "ASAN_OPTIONS":"detect_leaks=1:abort_on_error=1",
         "LSAN_OPTIONS":"exitcode=77","UBSAN_OPTIONS":"halt_on_error=1:print_stacktrace=1"}
    root=args.output
    if args.mode=="build":
        flags=["-DCMAKE_BUILD_TYPE=Release","-DCMAKE_CXX_COMPILER=g++-13",
               "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"]
        if args.sanitizers:
            flags.extend(["-DAERO_SANITIZE=ON",
                          "-DCMAKE_CXX_FLAGS=-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer",
                          "-DCMAKE_EXE_LINKER_FLAGS=-fsanitize=address,undefined"])
        if args.profile:
            flags.extend(["-DCMAKE_CXX_FLAGS=-pg","-DCMAKE_EXE_LINKER_FLAGS=-pg"])
        result=execute(root,"configure",["cmake","-S","/submission","-B",str(root/"build"),
                                         "-G","Ninja",*flags],args.timeout,env)
        if result["exit"]==0:
            result=execute(root,"build",["cmake","--build",str(root/"build"),"--parallel","4"],
                           args.timeout,env)
    elif args.mode=="elf":
        executable="/candidate/aerocore"
        result=execute(root,"dynamic",["readelf","-d",executable],12,env)
        if result["exit"]==0:
            result=execute(root,"symbols",["nm","--demangle",executable],12,env)
    else:
        cmd=["/candidate/aerocore","--mesh","/inputs/grid.aero","--config","/inputs/physics.json",
             "--out",str(root/"result.afld"),"--threads",str(args.threads)]
        if args.restart:
            cmd.extend(["--restart","/restart/seed.afld"])
        if args.steps is not None:
            cmd.extend(["--steps",str(args.steps)])
        if args.profile:
            env["GMON_OUT_PREFIX"]=str(root/"gmon")
        result=execute(root,"solver",cmd,args.timeout,env)
    print(json.dumps(result),flush=True)
    return result["exit"]


if __name__=="__main__":
    sys.exit(main())
