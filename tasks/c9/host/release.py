"""Take an actual immutable workspace export, rebuild it offline, and pack the deployment."""
from dataclasses import dataclass
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import uuid

from .protocol import CandidateFailure
from .runtime_images import python_base
from .timing_slot import background

ROOT=Path(__file__).resolve().parents[1]


def file_sha(path):
    with path.open("rb") as f:
        from hashlib import file_digest
        return file_digest(f,"sha256").hexdigest()


def docker(*args,**kwargs):
    context=os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
    prefix=["docker","--context",context] if context else ["docker"]
    return subprocess.run(prefix+list(map(str,args)),check=True,**kwargs)


def validate(archive):
    names=set()
    with tarfile.open(archive) as src:
        for member in src:
            path=Path(member.name)
            if path.is_absolute() or ".." in path.parts or path in names:
                raise ValueError("invalid or duplicate archive member")
            names.add(path)
            if not member.isfile() and not member.isdir():
                raise ValueError("deployment requires plain files or directories")
    return names


def export_tree(container, path, dest):
    with dest.open("xb") as out:
        docker("exec",container,"tar","--sort=name","--mtime=@0","--owner=0","--group=0","--numeric-owner",
               "-czf","-","-C",path,".",stdout=out)
    validate(dest)


def snapshot(container, destination):
    # Pausing stops background writers while the daemon copies the workspace.
    with TemporaryDirectory() as tmp:
        raw=Path(tmp)/"source.tar"
        docker("pause",container,stdout=subprocess.DEVNULL)
        try:
            with raw.open("wb") as stream:docker("cp",container+":/work/.", "-",stdout=stream)
        finally:docker("unpause",container,stdout=subprocess.DEVNULL)
        validate(raw)
        with tarfile.open(raw) as src, destination.open("xb") as output:
            with gzip.GzipFile(filename="",mode="wb",fileobj=output,mtime=0) as compressed:
                with tarfile.open(fileobj=compressed,mode="w") as out:
                    for member in sorted(src.getmembers(),key=lambda m:m.name):
                        content=src.extractfile(member) if member.isfile() else None
                        member.uid=member.gid=member.mtime=0
                        member.uname=member.gname=""
                        member.pax_headers={}
                        out.addfile(member,content)


class BuildFailure(CandidateFailure):
    """The isolated build command actually ran and failed to produce a usable release."""


# Protocol output and compiler diagnostics travel over separate streams. A daemon
# failure before the child runs must stay an infrastructure failure on replay.
BUILD_DRIVER = """
import json, subprocess, sys
from pathlib import Path
out=Path('/tmp/release')
out.mkdir()
try:
    child=subprocess.run(['sh','build.sh',str(out)],stdin=subprocess.DEVNULL,
                         stdout=sys.stderr,stderr=sys.stderr,timeout=600)
except subprocess.TimeoutExpired:
    reply={'state':'timed-out'}
else:
    reply={'state':'exited','code':child.returncode}
print(json.dumps(reply),flush=True)
"""


def build_worktree(label,work,destination):
    log=work/"build.log"
    with log.open("wb") as output:
        op=docker("exec","-w","/work",label,"python","-I","-c",BUILD_DRIVER,
                  stdout=subprocess.PIPE,stderr=output,timeout=635)
    reply=json.loads(op.stdout)
    if reply=={"state":"exited","code":0}:return
    if reply=={"state":"timed-out"}:
        reason="offline build timed out"
    elif reply.get("state")=="exited" and type(reply.get("code")) is int:
        reason=f"offline build exited with code {reply['code']}"
    else:
        raise RuntimeError("invalid offline compiler receipt")
    failed=destination.parent/"failed-builds"
    failed.mkdir(exist_ok=True)
    identifier=uuid.uuid4().hex
    log.rename(failed/(identifier+".log"))
    (failed/(identifier+".json")).write_text(json.dumps(reply))
    raise BuildFailure(reason)


@background()
def freeze(source_container,destination,desk_image="archcourt-desk:dev"):
    destination=Path(destination)
    if destination.exists():raise FileExistsError(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        root=Path(tmp)
        snap=root/"source.tar.gz"
        snapshot(source_container,snap)
        label="acbuild-"+uuid.uuid4().hex[:14]
        docker("run","-d","--name",label,"--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
               "--pids-limit","256","--cpus","2","--memory","1g","--memory-swap","1g",
               "--entrypoint","sleep",desk_image,"infinity",stdout=subprocess.DEVNULL)
        try:
            with snap.open("rb") as data:
                docker("exec","-i",label,"sh","-ec","find /work -mindepth 1 -maxdepth 1 -exec rm -rf {} +; tar xzf - --no-same-owner -C /work",stdin=data)
            build_worktree(label,root,destination)
            packed=root/"deployment.tar.gz"
            try:
                export_tree(label,"/tmp/release",packed)
            except ValueError as exc:
                raise BuildFailure("invalid files in the submitted deployment: "+str(exc)) from exc
        finally:
            docker("rm","-f",label,stdout=subprocess.DEVNULL)
        names=validate(packed)
        required=[Path("bin/gateway"),Path("bin/dispatcher")]
        required += [Path("services")/s/"src/main.py" for s in ("order-core","pricing-engine","ledger-settlement","rollup-analytics")]
        if set(required)-names:raise BuildFailure("deployment missing required service entrypoints")
        with TemporaryDirectory() as context:
            context=Path(context)
            shutil.copyfile(packed,context/"deployment.tar.gz")
            (context/"Dockerfile").write_text(f"FROM {python_base()}\nADD --chown=65534:65534 deployment.tar.gz /opt/archcourt/\n"
                "ENV PATH=/opt/archcourt/bin:${PATH} PYTHONPATH=/opt/archcourt PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1\n"
                "WORKDIR /opt/archcourt\nUSER 65534:65534\n")
            image="archcourt-sealed:"+file_sha(packed)[:24]
            docker("build","--network","none","-t",image,str(context),stdout=subprocess.DEVNULL)
        image_id=docker("image","inspect","--format","{{.Id}}",image,text=True,capture_output=True).stdout.strip()
        receipt=dict(source_sha=file_sha(snap),deployment_sha=file_sha(packed),image=image_id,tag=image)
        (root/"receipt.json").write_text(json.dumps(receipt,indent=2))
        root.rename(destination)
    return receipt
