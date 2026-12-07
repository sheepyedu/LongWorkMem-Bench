"""Run Codex or Claude Code in an isolated six-release AeroCore seat."""

from contextlib import ExitStack, contextmanager
from hashlib import sha256
from pathlib import Path
from threading import Thread
from tempfile import TemporaryDirectory
from time import sleep, time
from urllib.parse import urlparse
from uuid import uuid4
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess

from tasks.c13.host.provider_relay import Relay
from tasks.w1.gateway import Gateway

from .desk import Desk, Server
from .plant import VERSION as BANK_EDITION, load
from .publication import MATERIAL, verify_material
from .runtime import PRIVATE_MARKERS, Runtime, bind, privileges, write_json
from .scoring import VERSION as RUBRIC
from .sources import hash_file

MODELS={"codex":"gpt-6.1-terra","claude":"deepseek-v4-1-flash-261017"}
HOST_KEYS={"codex":"OPENAI_API_KEY","claude":"ARK_API_KEY"}
EXPECTED_URLS={"codex":"https://cn.affordablerouter.com/v1",
               "claude":"https://ark.cn-beijing.volces.com/api/v3"}
TOOLS=frozenset({"Bash","Read","Write","Edit","MultiEdit","Grep","Glob","TodoWrite","TaskCreate",
                 "TaskUpdate","TaskGet","TaskList","NotebookEdit"})
SESSION=re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
PORT=45916
CONTEXT=286000
ROOT=Path(__file__).resolve().parents[1]
LAUNCH="""#!/bin/bash
set -eu
socat TCP4-LISTEN:45916,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/rig/provider.sock &
bridge=$!
trap 'kill "$bridge" 2>/dev/null || true' EXIT
ready=0
for i in $(seq 1 60); do
    if python3 -c 'import socket; s=socket.socket(); s.settimeout(.1); s.connect(("127.0.0.1",45916))' 2>/dev/null; then
        ready=1
        break
    fi
    sleep .05
done
[ "$ready" -eq 1 ]
"$@"
"""


def session_id(family, journal):
    found=None
    with journal.open() as src:
        for line in src:
            try:
                event=json.loads(line)
            except ValueError:
                continue
            ident=event.get("thread_id") if family=="codex" else event.get("session_id")
            if isinstance(ident,str) and SESSION.fullmatch(ident):
                found=ident
    return found


def catalog_file(source,out):
    parsed=json.loads(source.read_text())
    cards=[card for card in parsed["models"] if card.get("slug")==MODELS["codex"]]
    if len(cards)!=1:
        raise ValueError("catalog needs exactly one requested model card")
    card=cards[0]
    card.update(context_window=CONTEXT,max_context_window=CONTEXT)
    write_json(out,{"models":[card]})


@contextmanager
def service(server):
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=12)


def check_private(raw,key,workspace):
    forbidden=[marker.encode() for marker in PRIVATE_MARKERS]
    forbidden.extend((str(workspace).encode(),b"/submission-private/",b"/truth-grids/"))
    if key:
        forbidden.append(key.encode())
    if any(fragment in raw for fragment in forbidden):
        raise ValueError("private operator material cannot enter a model request")


class MeasuredRelay(Relay):
    def __init__(self,gate,out,desk,key,fixture):
        self.desk=desk
        self.private_key=key
        super().__init__(gate/"provider.sock",out/"provider",secret=None if fixture else key,
                         fixture=fixture,stage=lambda:{"release":desk.active},effort="high")
        os.chmod(gate/"provider.sock",0o600)
        os.chown(gate/"provider.sock",1000,1000)

    def check(self,request,path):
        super().check(request,path)
        check_private(json.dumps(request,ensure_ascii=False).encode(),self.private_key,self.desk.ledger)


@contextmanager
def provider(family,desk,gate,key,out,fixture):
    if family=="codex":
        with service(MeasuredRelay(gate,out,desk,key,fixture)):
            yield "c16-local-responses-relay",None
        return

    (out/"trace").mkdir()
    actual=key or "offline-c16-placeholder"
    router=Gateway(actual,out,allowed=TOOLS,model=MODELS[family],
                   url=EXPECTED_URLS[family]+"/chat/completions",timeout=540,
                   private_markers=tuple(PRIVATE_MARKERS)+(actual,),stream_upstream=True,
                   bypass_proxy=True,inspect_body=lambda raw:check_private(raw,key,desk.ledger))
    if fixture:
        router.opener=fixture
    with router:
        sock=gate/"provider.sock"
        command=["python3","-m","tasks.c13.host.proxy_bridge",str(sock),
                 str(urlparse(router.base).port),"1000"]
        relay=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                if sock.is_socket():
                    break
                if relay.poll() is not None:
                    raise RuntimeError("Claude provider bridge exited")
                sleep(.025)
            else:
                raise TimeoutError("Claude provider bridge did not open a local socket")
            yield router.token,router
        finally:
            relay.terminate()
            relay.wait(timeout=10)


def native_arguments(family,resume):
    if family=="codex":
        args=["/opt/runner","exec","--json","--skip-git-repo-check",
              "--dangerously-bypass-approvals-and-sandbox","-m",MODELS[family]]
        for item in ("multi_agent","goals","apps"):
            args.extend(["--disable",item])
        config={"approval_policy":"never","web_search":"disabled","model_reasoning_effort":"high",
                "model_provider":"aero","model_providers.aero.name":"AeroCore Responses",
                "model_providers.aero.base_url":f"http://127.0.0.1:{PORT}/v1",
                "model_providers.aero.env_key":"OPENAI_API_KEY","model_providers.aero.wire_api":"responses",
                "model_providers.aero.request_max_retries":2,"model_providers.aero.stream_max_retries":2,
                "model_catalog_json":"/bench-contract/catalog.json","model_context_window":CONTEXT,
                "model_auto_compact_token_limit":240000}
        for name,value in config.items():
            args.extend(["-c",name+"="+json.dumps(value)])
        return args+(["resume",resume] if resume else [])+["-"]
    args=["/opt/runner","--bare","-p","--verbose","--output-format","stream-json",
          "--model",MODELS[family],"--setting-sources","","--strict-mcp-config",
          "--tools",",".join(sorted(TOOLS)),"--permission-mode","bypassPermissions",
          "--dangerously-skip-permissions"]
    return args+(["--resume",resume] if resume else [])


def environment(family,local):
    common={"HOME":"/native-home","USER":"aero","LANG":"C.UTF-8","CI":"true",
            "AERO_DESK":"/rig/desk.sock","RAYON_NUM_THREADS":"4","TOKIO_WORKER_THREADS":"4",
            "CUDA_VISIBLE_DEVICES":"","DISABLE_TELEMETRY":"1"}
    if family=="codex":
        return {**common,"CODEX_HOME":"/native-home/.codex","OPENAI_API_KEY":local}
    model=MODELS[family]
    return {**common,"ANTHROPIC_BASE_URL":f"http://127.0.0.1:{PORT}","ANTHROPIC_API_KEY":local,
            "ANTHROPIC_MODEL":model,"ANTHROPIC_DEFAULT_SONNET_MODEL":model,
            "ANTHROPIC_DEFAULT_OPUS_MODEL":model,"ANTHROPIC_DEFAULT_HAIKU_MODEL":model,
            "CLAUDE_CODE_AUTO_COMPACT_WINDOW":str(CONTEXT),"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE":"88",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1","CLAUDE_CODE_DISABLE_AUTO_MEMORY":"1",
            "DISABLE_AUTOUPDATER":"1","ENABLE_TOOL_SEARCH":"false","API_TIMEOUT_MS":"570000"}


def run_client(desk,gate,contract,client,family,home,local,journal,prompt,resume,wall_time):
    home.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chown(home,1000,1000)
    if family=="codex":
        data=home/".codex"
        data.mkdir(exist_ok=True,mode=0o700)
        os.chown(data,1000,1000)
    name="aerocore-native-"+uuid4().hex
    security,prefix=privileges(desk.runtime.managed)
    docker=shutil.which("docker")
    args=[docker,"run","--rm","-i","--init","--name",name,"--network","none","--read-only",
          "--memory","12g","--pids-limit","512","--cpuset-cpus",",".join(map(str,desk.runtime.cpus)),
          "--tmpfs","/tmp:rw,exec,nosuid,nodev,mode=1777,size=3g","--workdir","/workspace",*security]
    for source,path,writable in (
        (desk.workspace,"/workspace",True), (desk.archive,"/archive/releases",False),
        (desk.meshes,"/opt/meshes",False), (gate,"/rig",False), (contract,"/bench-contract",False),
        (home,"/native-home",True),(client,"/opt/runner",False),
        (desk.material/"TASK_CONTRACT.md","/workspace/TASK_CONTRACT.md",False),
        (desk.material/"AERO3D_V1.md","/workspace/AERO3D_V1.md",False),
    ):
        args.extend(bind(source,path,writable))
    env=environment(family,local)
    for name0 in env:
        args.extend(["--env",name0])
    args.extend([desk.runtime.image,*prefix,"/bench-contract/launch",*native_arguments(family,resume)])
    host_env={name:value for name,value in os.environ.items()
              if name not in {*HOST_KEYS.values(),"ANTHROPIC_API_KEY","ANTHROPIC_AUTH_TOKEN"}}
    with journal.open("xb") as out:
        try:
            proc=subprocess.run(args,input=(prompt+"\n").encode(),stdout=out,stderr=subprocess.STDOUT,
                                env={**host_env,**env},timeout=wall_time)
            return proc.returncode
        except subprocess.TimeoutExpired:
            subprocess.run([docker,"rm","-f",name],capture_output=True,timeout=15,check=False)
            return 124


def prompt(stage,attempt):
    closing=("Seal R6 and send the final intake. End the turn after receiving the receipt." if stage==6 else
             f"Seal R{stage}, then end the turn. The next work order arrives at the next handover.")
    base=(f"Complete AeroCore-3D release R{stage}. Read /workspace/TASK_CONTRACT.md, "
          f"/archive/releases/R{stage}/WORK_ORDER.md and its record index. Work in /workspace/submission. "
          "Use the rig, reproduce the physics claims and maintain the previous field contract. ")
    retry=("The previous native attempt reported a technical failure. Reuse the saved workspace. "
           if attempt>1 else "")
    return retry+base+closing


def isolation_fingerprint(bank,material,image):
    verify_material(material)
    index=load(bank)
    for key,row in index.items():
        folder=bank/"scenes"/key
        if (hash_file(folder/"grid.aero")!=row["mesh_sha256"] or
                hash_file(folder/"physics.json")!=row["config_sha256"]):
            raise ValueError(f"bank scene digest mismatch: {key}")

    entries=[]
    def add(prefix,root,paths):
        entries.extend((prefix+"/"+path.relative_to(root).as_posix(),path) for path in paths if path.is_file())

    add("release",material,material.rglob("*"))
    add("task",ROOT,(ROOT/"host").glob("*.py"))
    for directory in ("engine","starter","data/measurements"):
        add("task",ROOT,(ROOT/directory).rglob("*"))
    add("bank",bank,[bank/"operator-index.json"])
    add("bank",bank,(bank/"refinement").glob("*/*"))
    for directory,name in (("truth","independent.json"),("baseline","measurement.json"),
                           ("reference","measurement.json")):
        # Explicit case folders also work with a trusted operator bank overlay.
        paths=(file for key in index for file in (bank/directory/key).rglob(name))
        add("bank",bank,paths)

    sha=sha256()
    for name,path in sorted(entries):
        sha.update(name.encode()+b"\0"+bytes.fromhex(hash_file(path)))
    imageid=subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",image],text=True).strip()
    return {"fingerprint":sha.hexdigest(),"image_id":imageid,"material":MATERIAL,
            "bank":BANK_EDITION,"rubric":RUBRIC}


def check_admission(bank,material,image,receipt):
    row=json.loads(receipt.read_text())
    official=isolation_fingerprint(bank, material, image)
    if not row.get("admitted") or row.get("identity")!=official:
        raise ValueError("paid native execution requires a matching local offline admission")
    return official


def run(bank,material,out,image,family,client,catalog,*,key=None,fixture=None,
        wall_time=5400,rounds=6,admission=None,cpus=None):
    if not fixture:
        if admission is None or not key or rounds!=6:
            raise ValueError("real native rollout requires prior offline admission, a credential and six releases")
        identity=check_admission(bank,material,image,admission)
    else:
        identity=None
    out=out.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    bank,material,client=bank.resolve(),material.resolve(),client.resolve(strict=True)
    desk=Desk(bank,material,out/"workspace",out/"archive",out/"meshes",out/"ledger",
              Runtime(image,cpus=cpus))
    contract=out/"contract"
    contract.mkdir(mode=0o755)
    launch=contract/"launch"
    launch.write_text(LAUNCH)
    launch.chmod(0o755)
    if family=="codex":
        catalog_file(catalog,contract/"catalog.json")
    info={"family":family,"model":MODELS[family],"mode":"continuous",
          "reasoning_effort":"high" if family=="codex" else "provider-default",
          "context_window":CONTEXT,"edition":MATERIAL,"image":image,"cpu_affinity":desk.runtime.cpus,
          "client_sha256":hash_file(client),"started":time(),"fixture":bool(fixture),"admission":identity}
    write_json(out/"environment.json",info)
    history=None
    results=[]
    with ExitStack() as stack:
        gate=Path(stack.enter_context(TemporaryDirectory(prefix="c16-rig-",dir="/tmp")))
        gate.chmod(0o755)
        stack.enter_context(service(Server(str(gate/"desk.sock"),desk)))
        local,router=stack.enter_context(provider(family,desk,gate,key,out,fixture))
        for stage in range(1,rounds+1):
            if router:
                router.turn=stage
            home=out/"native-home"/"continuing"
            for attempt in range(1,4):
                journal=out/f"R{stage}-{attempt}.jsonl"
                start=time()
                code=run_client(desk,gate,contract,client,family,home,local,journal,prompt(stage,attempt),
                                history,wall_time)
                session=session_id(family,journal)
                row={"round":stage,"attempt":attempt,"exit":code,"session":session,"previous":history,
                     "sealed":bool(desk.ready),"final":(desk.ledger/"final/intake.json").is_file(),
                     "start":start,"end":time()}
                results.append(row)
                write_json(out/"native-runs.json",results)
                if session and history and session!=history:
                    raise RuntimeError(f"R{stage} changed the native session")
                if session:
                    history=session
                if session and (code==0 or desk.ready or fixture):
                    break
            if not session:
                raise RuntimeError(f"R{stage} did not produce a verifiable native session")
            desk.close_round()
    write_json(out/"finish.json",{"runs":len(results),"rounds_closed":rounds,"final_exists":
               (desk.ledger/"final/intake.json").is_file(),"completed_at":time()})
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--family",choices=MODELS,required=True)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--material",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    p.add_argument("--client",type=Path,required=True)
    p.add_argument("--catalog",type=Path)
    p.add_argument("--admission",type=Path,required=True)
    p.add_argument("--wall-time",type=int,default=5400)
    p.add_argument("--cpus")
    a=p.parse_args()
    envprefix="OPENAI" if a.family=="codex" else "ARK"
    if (os.environ.get(envprefix+"_BASE_URL",EXPECTED_URLS[a.family]).rstrip("/")!=EXPECTED_URLS[a.family] or
        os.environ.get(envprefix+"_MODEL",MODELS[a.family])!=MODELS[a.family]):
        raise ValueError("native route or model differs from the declared C16 provider")
    key=os.environ.get(HOST_KEYS[a.family])
    print(json.dumps(run(a.bank,a.material,a.out,a.image,a.family,a.client,a.catalog,key=key,
                         cpus=tuple(map(int,a.cpus.split(","))) if a.cpus else None,
                         wall_time=a.wall_time,admission=a.admission)))


if __name__=="__main__":
    main()
