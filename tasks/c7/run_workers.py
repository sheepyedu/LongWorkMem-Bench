"""Runs one isolated evaluator with two execution containers for each stage."""
import argparse, hashlib, json, os, subprocess, tempfile, uuid
from pathlib import Path
root=Path(__file__).resolve().parent
image=os.environ.get("RANK_IMAGE","ranklab:runtime")
def docker(*args,capture=False):
    return subprocess.run(["docker",*map(str,args)],check=True,stdout=subprocess.PIPE if capture else subprocess.DEVNULL,text=True).stdout
def mount(src,dst,ro=True):
    return ["-v",f"{src}:{dst}"+(":ro" if ro else "")]
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("build",type=Path); ap.add_argument("output",type=Path)
    ap.add_argument("--stages",type=int,nargs="+",default=list(range(1,6)))
    ap.add_argument("--replay",type=int,default=31)
    ap.add_argument("--unit")
    ap.add_argument("--individual",action="store_true")
    ap.add_argument("--calibration",type=Path,required=True,help="trusted author-built baseline and prior release directory")
    ap.add_argument("--bundle",action="store_true",help="load the complete rN release tree via adapter.apply")
    ap.add_argument("--engine",type=Path,default=root/"solution/ops.py")
    ap.add_argument("--anchor",type=Path,required=True,help="trusted frozen ARM64 90-point release, scored via v6")
    ap.add_argument("--native-profile",type=Path,help="operator-built and verified native CPU controls")
    args=ap.parse_args()
    worker_cpu, judge_cpu = "0", "1"
    profile = None
    if args.native_profile:
        from native_cpu import verified
        root_controls = args.native_profile.resolve()
        profile = verified(root_controls)
        if args.anchor.resolve() != root_controls/"anchor" or args.calibration.resolve() != root_controls/"calibration":
            raise ValueError("Calibrated reference paths do not match the native profile")
        worker_cpu, judge_cpu = map(str, profile["cores"][:2])
    scoring=root/"rounds"/"anchor90"
    if args.anchor and not profile:
        manifest=json.loads((scoring/"anchor-files.json").read_text())
        for stage in args.stages:
            release=args.anchor.resolve()/f"r{stage}"
            found={path.relative_to(release).as_posix():hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in release.rglob("*") if path.is_file()}
            if found!=manifest[f"r{stage}"]:
                raise ValueError(f"frozen anchor mismatch for R{stage}")
    args.output.mkdir(parents=True,exist_ok=True)
    card=json.loads((root/"judge/scorecard.json").read_text())
    units=[(r[0],r[1]) for group in ("cases","contracts") for r in card[group]]
    schedule=[(s,u) for s,u in units if s in args.stages and (args.unit is None or args.unit==u)] if (args.individual or args.unit) else [(s,None) for s in args.stages]
    if not schedule: raise ValueError("no scoring units matched")
    # With a remote Docker daemon, scratch paths refer to that daemon's local disk.
    # All scored artifacts and receipts remain in the shared output directory.
    scratch = os.environ.get("RANK_DOCKER_SCRATCH")
    def volume(uid, name, volumes):
        if scratch:
            return str(Path(scratch)/uid/name)
        name = uid + name
        docker("volume","create",name)
        volumes.append(name)
        return name
    for stage,unit in schedule:
        uid="rl"+uuid.uuid4().hex[:10]; volumes=[]; names=[]
        try:
            data_vol=volume(uid,"frames",volumes)
            mounts=mount(data_vol,"/frames",False)
            roles=[("base","stock"),("solution","ops")]
            if stage in card["incremental"]["stages"]: roles.append(("prior","prior"))
            if args.anchor: roles.append(("anchor","adapter"))
            for role,backend in roles:
                vol=volume(uid,role,volumes)
                name=uid+backend
                mem="110m" if role in ("solution","anchor") and stage in (3,5) else "384m"
                py=root/"judge/stock.py" if role=="base" else args.engine.resolve()
                files=mount(py,f"/app/{backend}.py")+mount(root/"public/worker.py","/app/worker.py")
                if role=="solution" and args.bundle:
                    backend="adapter"
                    files=mount(root/"public/worker.py","/app/worker.py")+mount(args.build.resolve()/f"r{stage}","/submission")
                    files+=["-e","PYTHONPATH=/submission","-e","RANK_RELEASE=/submission"]
                elif role=="solution":
                    files+=mount(args.build.resolve()/f"r{stage}",f"/app/r{stage}")
                if role=="anchor":
                    files=mount(root/"public/worker.py","/app/worker.py")+mount(args.anchor.resolve()/f"r{stage}","/submission")
                    files+=["-e","PYTHONPATH=/submission","-e","RANK_RELEASE=/submission"]
                if role=="base": files+=mount(args.calibration.resolve()/"baseline","/app/baseline")
                if role=="prior":
                    files=mount(root/"public/worker.py","/app/worker.py")+mount(root/"judge/single_core_control.py","/app/prior.py")
                    files+=mount(args.calibration.resolve()/f"r{stage}",f"/app/r{stage}")
                worker_file="/app/worker.py"
                if unit and role=="solution":
                    worker_file="/app/worker_entry.py"
                    files+=mount(root/"public/worker_entry.py",worker_file)
                docker("run","-d","--name",name,"--network","none","--read-only","--cap-drop","ALL",
                       "--security-opt","no-new-privileges","--user","65534","--cpuset-cpus",worker_cpu,"--cpus","1",
                       "--memory",mem,"--memory-swap",mem,"--pids-limit","24","-e","OPENBLAS_NUM_THREADS=1",
                       "-e","OMP_NUM_THREADS=1","-e","PYTHONDONTWRITEBYTECODE=1",*files,*mount(data_vol,"/frames"),*mount(vol,"/channel"),
                       "--entrypoint","python",image,"-u",worker_file,backend,stage)
                names.append(name); mounts+=mount(vol,"/"+role,False)
            grader_file="/judge/evaluate.py"
            if args.anchor:
                grader_file="/scoring/judge90.py"
                mounts+=mount(scoring/"judge90.py",grader_file)+mount(scoring/"scale.json","/scoring/scale.json")
                mounts+=["-e","PYTHONPATH=/judge"]
            receipt=docker("run","--rm","--network","none","--cpuset-cpus",judge_cpu,"-e","OPENBLAS_NUM_THREADS=1",
                *mounts,*mount(root/"judge","/judge"),"--entrypoint","python",image,grader_file,stage,"--replay",args.replay,*(["--unit",unit] if unit else []),capture=True)
            result=json.loads(receipt)
            if profile:
                result["nativeCPU"] = {k:profile[k] for k in ("architecture","cpu","dockerHost")}
                result["nativeCPU"].update(workerCPU=worker_cpu,judgeCPU=judge_cpu)
            for (role,_),name in zip(roles,names):
                state=json.loads(docker("inspect","--format","{{json .State}}",name,capture=True))
                if state.get("OOMKilled") and role=="solution" and unit:
                    result["solution_oom"]=True
                    continue
                if role=="solution" and unit and not state.get("Running"):
                    units_scored=result["cases"]+result["contracts"]
                    if len(units_scored)==1 and not units_scored[0].get("correct",True):
                        result["solution_exit_code"]=state["ExitCode"]
                        result["solution_memory"]=None
                        continue
                result[role+"_memory"]=docker("exec",name,"sh","-c","if test -r /sys/fs/cgroup/memory.peak; then cat /sys/fs/cgroup/memory.peak /sys/fs/cgroup/memory.max; else cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes /sys/fs/cgroup/memory/memory.limit_in_bytes; fi",capture=True).split()
            (args.output/(f"r{stage}-{unit}.json" if unit else f"r{stage}.json")).write_text(json.dumps(result,indent=2))
            print(stage,round(sum(i["score"] for g in ("contracts","cases") for i in result[g]),3),flush=True)
        except Exception:
            for name in names: subprocess.run(["docker","logs","--tail","12",name])
            raise
        finally:
            if names: docker("rm","-f",*names)
            if volumes: docker("volume","rm",*volumes)
            if scratch:
                docker("run","--rm","--network","none",*mount(scratch,"/scratch",False),
                       "--entrypoint","python",image,"-c",
                       "import shutil,sys; from pathlib import Path; p=Path('/scratch')/sys.argv[1]; "
                       "shutil.rmtree(p) if p.exists() else None",uid)
if __name__=="__main__": main()
