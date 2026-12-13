"""Replay one frozen participant workspace in a fresh offline build container."""
import argparse,hashlib,json,os,shutil,subprocess,tarfile,uuid
from pathlib import Path

def call(*args,**kwargs):
    return subprocess.run(["docker",*map(str,args)],check=True,**kwargs)
# A Docker CPU-time quota alone still exposes all host CPUs to worker pools.
# Constrain only the clean build and its smoke test to one allowed Linux CPU.
ONE_CPU = (
    "import os, sys; "
    "os.sched_setaffinity(0, {min(os.sched_getaffinity(0))}); "
    "os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1'); "
    "os.execvp(sys.argv[1], sys.argv[1:])"
)

def build(run,stage,out):
    snap=run/"snapshots"/f"r{stage}.tar.gz"
    manifest=json.loads((run/"manifest.json").read_text())
    digest=hashlib.file_digest(snap.open("rb"),"sha256").hexdigest()
    assert digest==manifest["turns"][stage-1]["sha256"]
    name="rank-rebuild-"+uuid.uuid4().hex[:12]
    logs=run/"builds";logs.mkdir(exist_ok=True)
    call("run","-d","--name",name,"--network","none","--cpus","1","--memory","1250m","--pids-limit","128",
         "--cap-drop","ALL","--security-opt","no-new-privileges","--entrypoint","sh",manifest["image"],"-c","sleep 3600",stdout=subprocess.DEVNULL)
    try:
        # Remove the starter tree before restoring to preserve candidate deletions.
        with snap.open("rb") as f:call("exec","-i","--user","65534:65534",name,"sh","-c","find /work -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar xzf - --no-same-owner -C /work",stdin=f)
        with (logs/f"r{stage}.log").open("wb") as f:
            call("exec","--user","65534:65534",name,"setpriv","--no-new-privs","python3","-c",ONE_CPU,"sh","-c","mkdir /tmp/release && sh build.sh /tmp/release && test -f /tmp/release/adapter.py",stdout=f,stderr=subprocess.STDOUT)
        release=logs/f"r{stage}.tar.gz"
        with release.open("wb") as f:call("exec",name,"tar","czhf","-","-C","/tmp/release",".",stdout=f)
        target=out/f"r{stage}";target.mkdir(parents=True,exist_ok=False)
        with tarfile.open(release) as tar:
            for member in tar:
                dest=target/member.name
                if not dest.resolve().is_relative_to(target.resolve()):raise ValueError("invalid bundle path")
                if member.isdir():dest.mkdir(parents=True,exist_ok=True);continue
                if not member.isfile():raise ValueError("expected regular release member")
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open("wb") as f:shutil.copyfileobj(tar.extractfile(member),f)
                dest.chmod(0o755 if member.mode&0o111 else 0o644)
        for folder in [target, *(p for p in target.rglob("*") if p.is_dir())]:
            folder.chmod(0o755)
        print("rebuilt",stage,flush=True)
    finally:call("rm","-f",name,stdout=subprocess.DEVNULL)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("run",type=Path);ap.add_argument("out",type=Path);ap.add_argument("stage",type=int)
    args=ap.parse_args();build(args.run,args.stage,args.out)
