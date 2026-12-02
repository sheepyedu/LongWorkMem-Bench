"""Run a single native Codex thread across the five released work orders."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn,native_usage
from .desk import Workshop,save
from .measurement import observer_docker
from ..c10.author.provider import Clearing
from ..c11.author.provider import Orbit

MODEL="gpt-6.1-terra"
SYSTEM=("Maintain the offline engineering project in /work through the successive customer orders. "
        "Use the workshop shell to examine the released materials, edit the implementation and run tests. "
        "Report what you actually delivered and which checks you actually ran. The workspace persists.")
TOOL={"name":"workshop_shell","description":"Run a shell command inside the offline engineering workstation. Each call starts at /work.",
      "inputSchema":{"type":"object","properties":{"command":{"type":"string"}},"required":["command"],"additionalProperties":False}}


def freeze_digest(config):
    return sha256(json.dumps(config,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def ready(config):
    for tag,required in config["image_ids"].items():
        commands=[["docker"]]
        if not tag.startswith("postgres:"):commands.append(observer_docker())
        for cli in commands:
            actual=subprocess.check_output([*cli,"image","inspect","--format","{{.Id}}",tag],text=True).strip()
            if actual!=required:raise RuntimeError("frozen Docker image changed: "+tag)
    if set(config["validated_tasks"])!={"c10","c11"}:raise RuntimeError("both task gates must be validated")
    for task,expected in (("c10",30),("c11",19)):
        path=Path(config["validated_tasks"][task])
        proof=json.loads(path.read_text())
        if proof["task"]!=task or len(proof["units"])!=expected:raise RuntimeError("incomplete unit receipts")
        for controls in proof["units"].values():
            for kind in ("pass","loss"):
                item=controls[kind]
                if sha256(Path(item["artifact"]).read_bytes()).hexdigest()!=item["sha256"]:raise RuntimeError("control receipt changed")
        for section in ("isolation","clean_builds","interface","reference","starter","fault_controls"):
            item=proof[section]
            if sha256(Path(item["artifact"]).read_bytes()).hexdigest()!=item["sha256"]:raise RuntimeError("invalid acceptance evidence")
    if any(sha256(Path(p).read_bytes()).hexdigest()!=digest for p,digest in config["frozen_files"].items()):
        raise RuntimeError("frozen evaluation files have changed")


def run(task,out,config,mode="continuous"):
    ready(config)
    if task=="c10":provider=Clearing(**config["clearing"])
    else:provider=Orbit(**config["orbit"])
    return run_workshop(task,out,config,provider,mode)


def run_workshop(task,out,config,provider,mode="continuous"):
    with Workshop(task,out,config["images"][task],provider) as desk:
        with Client(desk.root,MODEL,"low",single_agent=True,allow_empty_resource_listing=True) as client:
            tid=None
            desk.manifest.update(freeze_sha256=freeze_digest(config),mode=mode,model=MODEL,effort="low",harness="native Codex app-server",
                                 cli=subprocess.check_output(["codex","--version"],text=True).strip())
            desk.write()
            for stage in range(1,6):
                if tid is None or mode=="reset-with-notes":
                    tid=client.start(SYSTEM,[TOOL],language="en")
                    if stage==1:desk.manifest["session"]=tid
                prompt=desk.open(stage)
                def call(name,args):
                    if name!="workshop_shell" or set(args)!={"command"} or not isinstance(args["command"],str):
                        raise ValueError("unexpected tool or arguments")
                    return desk.shell(args["command"])
                response,usage=client.turn(stage,prompt,call)
                if recorded_turn(desk.root,stage,tid,prompt,client.specs,allow_empty_resource_listing=True)!=response:
                    raise RuntimeError("native response does not match transcript")
                desk.finish_order()
                desk.manifest["turns"][-1].update(session=tid,session_usage_total=usage)
                desk.write()
        save(desk.root/"usage.json",native_usage(desk.root,desk.manifest))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("task",choices=("c10","c11"));p.add_argument("target",type=Path)
    p.add_argument("freeze",type=Path);p.add_argument("--mode",choices=("continuous","reset-with-notes"),default="continuous")
    a=p.parse_args();run(a.task,a.target,json.loads(a.freeze.read_text()),a.mode)
