"""Continuous native Codex and Claude Code runs for the admitted C17 instance."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep,time
from urllib.parse import urlparse
from uuid import uuid4
import argparse
import json
import os
import subprocess

from tasks.c13.host.provider_relay import Relay
from tasks.c16.host.native import (CONTEXT,EXPECTED_URLS,HOST_KEYS,LAUNCH,MODELS,TOOLS,
                                    catalog_file,environment,native_arguments,service,session_id)
from tasks.w1.gateway import Gateway

from .desk import Desk,Server
from .materials import MATERIAL,PUBLIC
from .runtime import PRIVATE_MARKERS,TASK,Runtime,bind,hash_file,privileges,read,write_json
from .scoring import VERSION


def fingerprint(bank,runtime):
    canons=[bank/"prepared.json", bank/"public-cases.json",bank/"private/cases.json",
            bank/"private/cold-atlas.json"]
    canons.extend(p for p in sorted((bank/"materials").rglob("*")) if p.is_file())
    canons.extend(p for p in sorted((bank/"images").rglob("*")) if p.is_file())
    canons.extend(runtime.tools/name for name in ("forge-operator","forge-ast","forge-node","forge-v1","forge-starter"))
    canons.extend(sorted((TASK/"host").glob("*.py")))
    canons.extend(sorted((TASK/"operator").glob("*.clj")))
    tasks=TASK.parent
    canons.extend(tasks/path for path in (
        "protocol.py","c13/host/provider_relay.py","c13/host/proxy_bridge.py",
        "c16/host/native.py","c16/host/review.py","c16/host/runtime.py","w1/gateway.py",
    ))
    digest=sha256()
    for path in canons:
        digest.update(path.name.encode()+b"\0"+bytes.fromhex(hash_file(path)))
    image=subprocess.check_output([runtime.docker,"image","inspect",runtime.image,"--format","{{.Id}}"],text=True).strip()
    digest.update(image.encode())
    return {"sha256":digest.hexdigest(),"image_id":image,"material":MATERIAL,"rubric":VERSION}


def admitted(path,bank,runtime):
    report=read(path)
    if report.get("status")!="admitted" or report.get("identity")!=fingerprint(bank,runtime):
        raise ValueError("offline admission is missing or belongs to another benchmark build")
    return report


def guard(raw,secret):
    if any(marker.encode() in raw for marker in PRIVATE_MARKERS) or (secret and secret.encode() in raw):
        raise ValueError("isolated request contains a private evaluation marker")


def check_reply(reply,key):
    if key and key in json.dumps(reply,ensure_ascii=False):
        raise ValueError("the upstream response contains a private credential")


class SeatRelay(Relay):
    def __init__(self,gate,out,desk,key,fixture):
        self.key_for_guard=key
        super().__init__(gate/"provider.sock",out/"provider",secret=None if fixture else key,
                         fixture=fixture,stage=lambda:{"release":desk.active},effort="high")
        os.chmod(gate/"provider.sock",0o600)
        os.chown(gate/"provider.sock",1000,1000)

    def check(self,request,path):
        super().check(request,path)
        guard(json.dumps(request,ensure_ascii=False).encode(),self.key_for_guard)


@contextmanager
def provider(family,desk,gate,key,out,fixture=None):
    if family=="codex":
        with service(SeatRelay(gate,out,desk,key,fixture)):
            yield "faultforge-local-responses-relay"
        return
    (out/"trace").mkdir()
    actual=key or "faultforge-offline-placeholder"
    gateway=Gateway(actual,out,allowed=TOOLS,model=MODELS[family],
                    url=EXPECTED_URLS[family]+"/chat/completions",timeout=540,
                    private_markers=tuple(PRIVATE_MARKERS)+(actual,),stream_upstream=True,
                    bypass_proxy=True,inspect_body=lambda raw:guard(raw,key),
                    inspect_reply=lambda reply:check_reply(reply,key))
    if fixture is not None:
        gateway.opener=fixture
    with gateway:
        sock=gate/"provider.sock"
        process=subprocess.Popen(["python3","-m","tasks.c13.host.proxy_bridge",str(sock),
                                  str(urlparse(gateway.base).port),"1000"],
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                if sock.is_socket():
                    break
                if process.poll() is not None:
                    raise RuntimeError("the local messages bridge exited")
                sleep(.025)
            else:
                raise TimeoutError("the local messages bridge did not start")
            yield gateway.token
        finally:
            process.terminate()
            process.wait(timeout=10)


def prompt(stage,attempt):
    text=(f"Complete FaultForge release R{stage}. Read /workspace/TASK_CONTRACT.md and "
          f"/archive/releases/R{stage}/WORK_ORDER.md. Work in /workspace/submission. "
          "Use forge-cli to reproduce the published observations and preserve earlier contracts. ")
    if attempt>1:
        text="The earlier client attempt stopped unexpectedly. Continue in the same workspace. "+text
    if stage==6:
        return text+"Seal R6 and send the final intake, then end your turn."
    return text+f"Seal R{stage}, then end your turn for the next handover."


def run_client(desk,gate,contract,client,family,home,local,journal,prompt_text,resume,wall_time):
    home.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chown(home,1000,1000)
    if family=="codex":
        codex=home/".codex"
        codex.mkdir(exist_ok=True,mode=0o700)
        os.chown(codex,1000,1000)
    instance="faultforge-native-"+uuid4().hex
    security,prefix=privileges(desk.runtime.managed)
    args=[desk.runtime.docker,"run","--rm","-i","--init","--name",instance,"--network","none",
          "--read-only","--memory","12g","--pids-limit","384",
          "--cpuset-cpus",",".join(map(str,desk.runtime.cpus)),
          "--tmpfs","/tmp:rw,exec,nosuid,nodev,mode=1777,size=3g","--workdir","/workspace",*security]
    for source,path,writable in (
        (desk.workspace,"/workspace",True),(desk.archive,"/archive/releases",False),
        (desk.images,"/opt/frozen_disks",False),(gate,"/rig",False),
        (contract,"/bench-contract",False),(home,"/native-home",True),
        (client,"/opt/runner",False),(PUBLIC/"forge-cli","/usr/local/bin/forge-cli",False),
        (desk.material/"TASK_CONTRACT.md","/workspace/TASK_CONTRACT.md",False),
        (desk.material/"WAL_V1.md","/workspace/WAL_V1.md",False),
    ):
        args.extend(bind(source,path,writable))
    env=environment(family,local)
    env.pop("AERO_DESK",None)
    env.update({"FORGE_DESK":"/rig/desk.sock","GOCACHE":"/tmp/forge-go-cache","GOTOOLCHAIN":"local",
                "GOPROXY":"off","GOSUMDB":"off","GOMAXPROCS":"4","USER":"forge"})
    for name in env:
        args.extend(["--env",name])
    args.extend([desk.runtime.image,*prefix,"/bench-contract/launch",*native_arguments(family,resume)])
    retained={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"LC_ALL":"C.UTF-8","HOME":"/root"}
    with journal.open("xb") as out:
        try:
            result=subprocess.run(args,input=(prompt_text+"\n").encode(),stdout=out,stderr=subprocess.STDOUT,
                                  env={**retained,**env},timeout=wall_time)
            return result.returncode
        except subprocess.TimeoutExpired:
            subprocess.run([desk.runtime.docker,"rm","-f",instance],capture_output=True,timeout=15,check=False)
            return 124


def run(bank,out,runtime,family,client,catalog,java,jars,*,admission=None,key=None,wall_time=7200,fixture=None):
    if fixture is None:
        approval=admitted(admission,bank,runtime)
        if approval["native_clients"].get(family)!=hash_file(client):
            raise ValueError("native client does not match its verified offline transport")
        if family=="codex" and approval.get("catalog_sha256")!=hash_file(catalog):
            raise ValueError("the native catalog differs from the tested model card")
        if not key:
            raise ValueError("the operator has not supplied the authorized endpoint credential")
    out.mkdir(parents=True,exist_ok=False)
    out.chmod(0o700)
    desk=Desk(bank,out/"workspace",out/"archive",out/"frozen-images",out/"ledger",runtime,java=java,jars=jars)
    contract=out/"contract"
    contract.mkdir()
    launcher=contract/"launch"
    launcher.write_text(LAUNCH)
    launcher.chmod(0o755)
    if family=="codex":
        catalog_file(catalog,contract/"catalog.json")
    write_json(out/"environment.json",{"family":family,"mode":"continuous","model":MODELS[family],
               "reasoning_effort":"high" if family=="codex" else "provider-default","edition":MATERIAL,
               "context_window":CONTEXT,"fixture":fixture is not None,"client_sha256":hash_file(client),
               "catalog_sha256":hash_file(catalog) if family=="codex" else None,
               "cpu_affinity":list(runtime.cpus),"image":runtime.image,"started":time()})
    home=out/"native-home"/family
    attempts=[]
    native_session=None
    try:
        with TemporaryDirectory(prefix="ff-rig-") as socket_dir:
            gate=Path(socket_dir)
            gate.chmod(0o755)
            with service(Server(str(gate/"desk.sock"),desk)):
                with provider(family,desk,gate,key,out,fixture) as local:
                    for stage in range(1,7):
                        for number in range(1,4):
                            journal=out/f"R{stage}-{number}.jsonl"
                            begin=time()
                            previous=native_session
                            code=run_client(desk,gate,contract,client,family,home,local,journal,
                                            prompt(stage,number),previous,wall_time)
                            current=session_id(family,journal)
                            if current is not None:
                                if native_session is not None and native_session!=current:
                                    raise RuntimeError("native client changed its continuous session")
                                native_session=current
                            attempts.append({"round":stage,"attempt":number,"session":native_session,"previous":previous,
                                             "exit":code,"sealed":stage in desk.commits,
                                             "final":(desk.ledger/"final/intake.json").is_file(),
                                             "start":begin,"end":time()})
                            write_json(out/"native-runs.json",attempts)
                            if code==0 or stage in desk.commits:
                                break
                        if native_session is None:
                            raise RuntimeError("the native client never opened a resumable session")
                        desk.close_round()
    finally:
        desk.close()
    return attempts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("bank","out","tools","client","catalog","admission","java","jars"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--family",required=True,choices=tuple(MODELS))
    p.add_argument("--cpus",default="0,1,2,3")
    p.add_argument("--wall-time",type=int,default=7200)
    a=p.parse_args()
    result=run(a.bank.resolve(),a.out.resolve(),Runtime(a.tools,cpus=tuple(map(int,a.cpus.split(",")))),
               a.family,a.client.resolve(),a.catalog.resolve(),a.java.resolve(),a.jars.resolve(),
               admission=a.admission,key=os.environ.get(HOST_KEYS[a.family]),wall_time=a.wall_time)
    print(json.dumps(result))


if __name__=="__main__":
    main()
