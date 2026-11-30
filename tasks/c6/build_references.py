"""Export five separately built native extensions and a matched upstream baseline."""
import argparse, os, shutil, subprocess, uuid
from pathlib import Path
root=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument("destination",type=Path)
parser.add_argument("--optimized90",action="store_true",help="build the new optimized entry from its versioned sources")
args=parser.parse_args()
source=(root/"rounds"/"anchor90" if args.optimized90 else root)/"solution"
dest=args.destination.resolve()
dest.mkdir(parents=True,exist_ok=True)
image=os.environ.get("RANK_BUILDER","ranklab:builder")
name="lwm-rank-build-"+uuid.uuid4().hex[:10]
def docker(*args): subprocess.run(["docker",*map(str,args)],check=True)
docker("create","--name",name,"--network","none","--entrypoint","sh",image,"-c","sleep 3600")
try:
    docker("start",name)
    docker("cp",str(source)+"/.",name+":/app/")
    for tag in ("baseline","r1","r2","r3","r4","r5"):
        flags=["1","--stock"] if tag=="baseline" else [tag[1:]]
        docker("exec","-w","/app",name,"python","build.py",*flags)
        (dest/tag).mkdir(exist_ok=True)
        docker("cp",f"{name}:/app/{tag}/_nd_image.so",dest/tag/"_nd_image.so")
        if tag!="baseline": shutil.copy2(source/"ops.py",dest/tag/"adapter.py")
finally: docker("rm","-f",name)
