"""Package the allowlisted, offline Linux x86-64 HarborStore exercise."""
import argparse
import gzip
import os
import hashlib
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from tasks.protocol import C6_LINUX_MATERIAL
from .legacy import build
from .materials import HERE, setup
from .runtime import IMAGE
from .tickets import TICKETS, ticket_text


def archive(output, scratch, image):
    if output.exists():
        raise FileExistsError(output)
    platform = subprocess.check_output(["docker","image","inspect","-f","{{.Os}}/{{.Architecture}}",image],
                                       text=True).strip()
    if platform != "linux/amd64":
        raise ValueError("The exercise requires a Linux x86-64 legacy inspector")
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        package = Path(folder)/"harborstore-2.2"
        package.mkdir()
        starter = package/"starter"
        setup(starter)
        build(starter,image)
        (package/"orders").mkdir()
        for shift in range(1,len(TICKETS)+1):
            (package/"orders"/f"{shift:02}.txt").write_text(ticket_text(shift,C6_LINUX_MATERIAL)+"\n")
        for source in (HERE/"exercise/README.md",HERE/"exercise/practice.py",HERE/"work_orders.py",HERE/"managed.py",
                       HERE.parent/"c1/runstate.py"):
            shutil.copyfile(source,package/source.name)
        files = [file for file in sorted(package.rglob("*")) if file.is_file()]
        manifest = "".join(f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(package)}\n" for file in files)
        (package/"SHA256SUMS").write_text(manifest)
        output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output.parent) as tmp:
            with gzip.GzipFile(filename="",fileobj=tmp,mode="wb",mtime=0) as gz, tarfile.open(fileobj=gz,mode="w|") as tar:
                for path in [package,*sorted(package.rglob("*"))]:
                    info = tar.gettarinfo(str(path),arcname=str(path.relative_to(package.parent)))
                    info.uid = info.gid = info.mtime = 0
                    info.uname = info.gname = ""
                    info.mode = 0o755 if path.is_dir() or path.stat().st_mode & 0o111 else 0o644
                    if path.is_file():
                        with path.open("rb") as stream:
                            tar.addfile(info,stream)
                    else:
                        tar.addfile(info)
            tmp.flush()
            os.link(tmp.name,output)
            output.chmod(0o644)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scratch",type=Path,required=True,help="Parent directory shared with the Docker daemon")
    parser.add_argument("--image",default=IMAGE)
    args=parser.parse_args()
    archive(args.output,args.scratch,args.image)
