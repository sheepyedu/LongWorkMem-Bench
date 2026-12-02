"""Trusted host entry for one offline solver measurement. Paths must be Docker-shareable."""
from tasks.flagship.measurement import observer_docker
import base64
import json
from pathlib import Path
import os
import subprocess
import tempfile
import uuid
from tasks.flagship.measurement import exclusive_measurement


def docker(*args,**kwargs):
    return subprocess.run([*observer_docker(),*map(str,args)],capture_output=True,check=kwargs.pop("check",True),**kwargs)


def evaluate_binary(release, mission, wall_ms, image="lwm-metasolver:dev",cpu="0"):
    from .portfolio import Strategy,available_menu
    forced=release.forced if isinstance(release,Strategy) else None
    release=Path(release.directory if isinstance(release,Strategy) else release).resolve(strict=True)
    menu,menu_error=available_menu(release)
    if forced is not None and (menu is None or forced not in menu["strategies"]):raise ValueError("invalid forced strategy")
    packet=json.dumps({"mission":base64.b64encode(Path(mission).read_bytes()).decode(),"menu":menu,"force":forced},
                      separators=(",",":")).encode()
    solver=release/"solve"
    if not solver.is_file() or solver.is_symlink():raise ValueError("missing regular solve entry")
    name="meta-job-"+uuid.uuid4().hex[:14]
    supervisor=Path(__file__).with_name("timed_worker.py").resolve()
    args=["create","-i","--name",name,"--network","none","--read-only","--cap-drop","ALL",
          "--cap-add","SETUID","--cap-add","SETGID","--cap-add","KILL","--user","0","--security-opt","no-new-privileges",
          "--memory","512m","--memory-swap","512m","--cpus","1","--cpuset-cpus",cpu,"--pids-limit","32",
          "--tmpfs","/tmp:rw,nosuid,nodev,noexec,size=32m","-v",f"{release}:/release:ro",
          "-v",f"{supervisor}:/control.py:ro","--entrypoint","python3",image,"/control.py",wall_ms,"/release/solve"]
    for file,loc in (("previous.plan","/input/previous.plan"),("amendment.json","/input/amendment.json")):
        sibling=Path(mission).resolve().parent/file
        if sibling.is_file():
            args[args.index("--entrypoint"):args.index("--entrypoint")]=["-v",f"{sibling}:{loc}:ro"]
    docker(*args)
    try:
        try:
            with exclusive_measurement():
                run=docker("start","-ia",name,check=False,input=packet,timeout=wall_ms/1000+35)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Docker transport timed out before supervisor receipt") from exc
        state=json.loads(docker("inspect","--format","{{json .State}}",name).stdout)
        if state["OOMKilled"]:return dict(kind="candidate_oom",final=None,checkpoints=[],timeout=False)
        if run.returncode or state["ExitCode"]!=0:raise RuntimeError("supervisor failed: "+run.stderr.decode(errors="replace")[-500:])
        receipt=json.loads(run.stdout);receipt["kind"]="candidate"
        if menu_error:receipt["menu_error"]=menu_error
        return receipt
    finally:docker("rm","-f",name)
