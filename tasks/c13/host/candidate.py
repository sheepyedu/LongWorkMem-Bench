"""Admission of rebuilt ELFs and lifecycle of a traced, offline verifier process."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .build import artifacts, source_tree
from .fuzz_transport import Worker
from .import_journal import channel, command_with_channel
from .oci import config
from .rootfs import clone_rootfs
from .syscalls import audit_trace, traced_command


def resident(pid):
    status=Path(f"/proc/{pid}/status").read_text()
    return {k:int(v.split()[0])*1024 for k,v in (line.split(":",1) for line in status.splitlines())
            if k in ("VmRSS","VmHWM")}


def drivers(directory):
    source=Path(__file__).parent
    directory.mkdir(exist_ok=True,parents=True)
    (directory/"measurement-start").write_bytes(b"C13")
    for file in ("query_worker.py","worker_output.py","cpu_profile.py","import_trap.py"):
        shutil.copyfile(source/file,directory/file)
    subprocess.run(["cc","-std=c11","-O2","-shared","-fPIC",source/"cpu_sampler.c",
                    "-Wl,-Bstatic","-lunwind","-Wl,-Bdynamic","-llzma","-ldl","-o",directory/"cpu_sampler.so"],check=True)


@contextmanager
def open_candidate(runtime,template,records,build,frozen,evidence,*,hash_seed=None):
    evidence=Path(evidence)
    evidence.mkdir(mode=0o700,parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="c13-offline-") as tmp:
        base=Path(tmp)
        base.chmod(0o711)
        root=base/"rootfs"
        clone_rootfs(template,root)
        verifier=root/"opt/c13-verifier"
        drivers(verifier)
        if frozen is not None:
            cached=verifier/"frozen_v1"
            cached.mkdir()
            for path in Path(frozen).glob("report-*.sgast"):
                if not path.is_symlink() and path.is_file():
                    shutil.copyfile(path,cached/path.name)
        src=base/"source"
        source_tree(src,records)
        compiled=src/"build"
        libs=[]
        for path in artifacts(build):
            rel=path.relative_to(build)
            dest=compiled/rel
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path,dest)
            libs.append("build/"+rel.as_posix())
        argv=["python3","-I","-S", "/opt/c13-verifier/query_worker.py"]
        if hash_seed is not None:
            # -I would ignore PYTHONHASHSEED. -P -s -S still exclude caller packages.
            argv=["python3","-P","-s","-S","/opt/c13-verifier/query_worker.py"]
        settings=config("verifier",root,argv,{"/workspace/submission":src},address_limit=12<<30)
        if hash_seed is not None:
            settings["process"]["env"].append(f"PYTHONHASHSEED={hash_seed}")
        (base/"config.json").write_text(json.dumps(settings))
        runner=[str(runtime),"--cgroup-manager=disabled","--root",str(base/"state")]
        traces=[]
        current=None
        pid_path=base/"worker.pid"
        def command():
            nonlocal current
            current="c13-query-"+uuid4().hex
            path=evidence/f"syscalls-{len(traces):03}.trace"
            traces.append(path)
            cmd=traced_command([*runner,"run","--bundle",str(base),"--preserve-fds=1","--pid-file",str(pid_path),current],path)
            return command_with_channel(cmd,fd)
        def cleanup():
            if current:
                subprocess.run([*runner,"delete","--force",current],capture_output=True,timeout=15)
            pid_path.unlink(missing_ok=True)
        try:
            with channel(evidence/"imports.jsonl") as fd, (evidence/"worker.stderr").open("wb") as errors:
                with Worker(command,env={"PATH":os.defpath,"LC_ALL":"C"},cwd=base,stderr=errors,cleanup=cleanup,pass_fds=(fd,)) as worker:
                    def call(op,case,timeout=15):
                        reply=worker.query({"op":op,"case":case},timeout)
                        if not isinstance(reply,dict) or set(reply)!={"value"}:
                            raise ValueError("Candidate operation failed")
                        return reply["value"]
                    yield call,lambda:resident(int(pid_path.read_text())),libs
        finally:
            results=[audit_trace(path,libs) for path in traces]
            (evidence/"runtime.json").write_text(json.dumps(results,indent=2)+"\n")
