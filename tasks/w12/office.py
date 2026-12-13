"""Trusted staging and shell transport for the two independent crun roles."""

import errno
import json
import os
from pathlib import Path
import shutil
import stat
import threading
import resource
from subprocess import PIPE

from tasks.c8.judge.resources import process_memory
from .oci import Container, ROLE_UID, SOCKET_DIR


def transfer_submission(work, name, target):
    """Freeze only a regular file reached below out/, even after participant renames."""
    if name not in ("dispatch_audit.json", "grid_hedge_model.xlsx"):
        raise ValueError("Unknown handover artifact")
    directory = os.open(work, os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        out = os.open("out", os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW, dir_fd=directory)
        try:
            fd = os.open(name, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK, dir_fd=out)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                os.close(fd)
                return False
            with os.fdopen(fd,"rb") as stream:
                with target.open("xb") as archive:
                    shutil.copyfileobj(stream,archive)
        finally:
            os.close(out)
    except OSError as exc:
        if exc.errno in (errno.ENOENT,errno.ENOTDIR,errno.ELOOP,errno.EACCES):
            return False
        raise
    finally:
        os.close(directory)
    return True


class Office:
    def __init__(self, run, images, runtime):
        self.run,self.images,self.runtime = map(Path,(run,images,runtime))
        self.state = self.run/"oci"
        self.work = self.run/"workspace"
        self.private = self.run/"private"
        self.visible = self.run/"released"
        for folder in (self.work,self.private,self.visible):
            folder.mkdir(parents=True,exist_ok=False)
        for name in ("notes","scratch","out"):
            (self.work/name).mkdir()
        (self.work/"inbox").symlink_to(SOCKET_DIR+"/inbox")
        (self.work/"input").symlink_to(SOCKET_DIR+"/input")
        for name in ("inbox","input"):
            (self.visible/name).mkdir()
        if os.geteuid()==0:
            for folder in (self.work,*(self.work/k for k in ("notes","scratch","out"))):
                os.chown(folder,ROLE_UID["participant"],ROLE_UID["participant"])
            os.chown(self.private,ROLE_UID["host-sim"],ROLE_UID["host-sim"])
        self.private.chmod(0o700)

    def invoke(self,role,argv,stdin=None):
        if role=="participant":
            mounts={"/work":(self.work,True),SOCKET_DIR:(self.visible,False)}
        else:
            mounts={"/private":(self.private,True)}
        with Container(self.runtime,self.state,role,self.images/role,argv,mounts,
                       stdin=PIPE,stdout=PIPE,stderr=PIPE, memory_limit=8*1024**3) as proc:
            peak=[0,0]
            stop=threading.Event()
            def observe():
                while not stop.is_set():
                    rss,hwm,_=process_memory(proc.process.pid)
                    peak[0]=max(peak[0],rss)
                    peak[1]=max(peak[1],hwm)
                    stop.wait(.05)
            sampler=threading.Thread(target=observe,daemon=True)
            sampler.start()
            try:
                stdout,stderr=proc.process.communicate(None if stdin is None else stdin.encode())
            finally:
                stop.set()
                sampler.join()
            sample={"role":role,"tree_rss_peak_bytes":peak[0],"vmhwm_bytes":peak[1],
                    "reaped_children_ru_maxrss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                    "rlimit_as_bytes":8*1024**3}
            with (self.run/"resources.jsonl").open("a") as f:
                f.write(json.dumps(sample)+"\n")
            return proc.process.returncode,stdout.decode(errors="replace"),stderr.decode(errors="replace")

    def shell(self, command):
        if type(command)!=str:
            raise ValueError("Expected a shell command")
        rc,out,err=self.invoke("participant",["/bin/sh","-c",command])
        return {"exit_code":rc,"stdout":out,"stderr":err}

    def business(self, op, args=None):
        request={"op":op,"args":args or {}}
        rc,out,err=self.invoke("host-sim",["/usr/local/bin/python3","-m","tasks.w12.service"],json.dumps(request))
        if rc:
            raise RuntimeError(f"GridSpan service failed ({rc}): {err[-1000:]}")
        return json.loads(out)

