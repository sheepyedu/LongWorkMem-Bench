"""Network-disabled participant containers. The verifier and credentials stay on the host."""
from .managed import docker_run, docker_exec
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import uuid

IMAGE=os.environ.get("C6_IMAGE","longworkmem-harbor:1")
WRITABLE=("services","platform","data","notes","out","scratch","target")

@contextmanager
def container(work, image=IMAGE, *, memory="800m", writable=WRITABLE, mounts=(), reap_children=False, private_dirs=()):
    if private_dirs and (writable or any(mode != "ro" for _, _, mode in mounts)):
        raise ValueError("Private grading volumes require read-only external mounts")
    name="harbor-"+uuid.uuid4().hex
    argv=["docker","run",*(["--init"] if reap_children else []),"--detach","--name",name,"--pull=never","--network","none","--read-only",
          "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","128",
          "--memory",memory,"--memory-swap",memory,"--cpus","1","--tmpfs","/tmp:rw,size=96m",
          "--user",f"{os.getuid()}:{os.getgid()}","-e","HOME=/tmp","-e","PYTHONDONTWRITEBYTECODE=1",
          "-v",f"{work.resolve()}:/workspace:ro","-w","/workspace"]
    for namepart in writable:
        path=work/namepart
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f"Invalid writable root {namepart}")
        argv+=["-v",f"{path.resolve()}:/workspace/{namepart}:rw"]
    for path in private_dirs:
        argv += ["--volume", path]
    for source, target, mode in mounts:
        argv+=["-v",f"{source}:{target}:{mode}"]
    try:
        subprocess.run(docker_run(argv,image,["sleep","infinity"]),check=True,stdout=subprocess.DEVNULL)
        if private_dirs:
            # Docker owns these anonymous volumes. Initialize them for a non-root seat.
            cmd = docker_exec(name, ["chmod", "1777", *private_dirs], interactive=False)
            cmd[2:2] = ["--user", "0"]
            subprocess.run(cmd, check=True)
        yield name
    finally:
        subprocess.run(["docker","rm","-f","-v",name],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)

def execute(name, argv, *, data=None, timeout=120):
    import tempfile
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        try:
            proc=subprocess.run(docker_exec(name,["timeout","--kill-after=2",str(timeout),*argv]),input=data,
                                stdin=subprocess.DEVNULL if data is None else None,
                                stdout=out,stderr=err,timeout=timeout+5)
            status=proc.returncode
        except subprocess.TimeoutExpired:
            status=124
        def collect(stream):
            stream.seek(0)
            raw=stream.read(1048577)
            if len(raw)>1048576:
                return raw[:65536].decode(errors="replace")+"\n[output truncated]"
            return raw.decode(errors="replace")
        return dict(status=status,stdout=collect(out),stderr=collect(err))
