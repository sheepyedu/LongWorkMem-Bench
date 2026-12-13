"""Run one persistent, offline Claude Code HarborStore league."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, LOCAL_QWEN, MODEL, URL
from tasks.w1.office import tool
from .budget import WallBudget, WallTimeLimit, grade_expired, set_paused
from .materials import HERE,MATERIAL,SCORING,write,inventory
from .runtime import IMAGE,container,execute
from .scenario import init,release,seal
from .tickets import TICKETS
from tasks.protocol import C6_LINUX_MATERIAL
from .snapshot import HANDOVER
from .probes import PROBE_EDITION

TOOLS=[tool("shell","Run a shell command in the offline Harbor platform checkout. Standalone desk status and desk submit are supported. Work orders name additional shell commands when applicable.",{"command":"Shell command"}),
       tool("status","Read current shift and handover status.",{}),
       tool("submit","Irrevocably seal this shift when ready.",{})]
ALLOWED={"mcp__harbor__"+t["name"] for t in TOOLS}
CONTEXT=("You operate the Harbor platform in a persistent offline desk. Use only the supplied Harbor tools. "
         "Read HANDBOOK.md, the current ticket and deployed sources. Implement and test the work. "
         "Use submit when ready to hand over. Later tickets arrive in subsequent user turns.")

def now():
    return datetime.now(timezone.utc).isoformat()

def dispatch(root,shift,name,requested,arguments):
    state=root/"trace"/f"submitted-{shift}"
    call,args=requested,arguments
    if not isinstance(args,dict):
        call="_invalid"
        args={}
    command=args.get("command")
    standalone=command.strip() if isinstance(command,str) else ""
    if call=="shell" and set(args)=={"command"} and standalone in ("desk status","desk submit"):
        call=standalone.split()[1]
        args={}
    if call=="shell" and set(args)=={"command"} and standalone=="desk pressure" and shift==8 and not state.exists():
        from .practice import practice
        image=subprocess.check_output(["docker","inspect","-f","{{.Image}}",name],text=True).strip()
        report=practice(root,image)
        value=dict(status=0 if report["status"]=="complete" else 1,stdout=json.dumps(report),stderr="")
    elif call=="status" and not args:
        value=dict(shift=shift,sealed=state.exists(),ticket=f"tickets/{shift:02}.txt")
    elif call=="submit" and not args:
        if not state.exists():
            subprocess.run(["docker","pause",name],check=True,stdout=subprocess.DEVNULL)
            state.touch()
        value=dict(shift=shift,sealed=True)
    elif call=="shell" and not state.exists() and set(args)=={"command"} and isinstance(args["command"],str):
        value=execute(name,["sh","-c",args["command"]],timeout=240)
    else:
        value=dict(error="unavailable operation")
    with (root/"trace"/f"tools-{shift}.jsonl").open("a") as stream:
        stream.write(json.dumps(dict(at=now(),call=requested,args=arguments,result=value))+"\n")
    return value

def serve(root,shift,name):
    for line in sys.stdin:
        msg=json.loads(line)
        if "id" not in msg:
            continue
        method=msg["method"]
        if method=="initialize":
            result=dict(protocolVersion=msg["params"]["protocolVersion"],capabilities=dict(tools={}),
                        serverInfo=dict(name="harbor",version=MATERIAL))
        elif method=="tools/list":
            result={"tools":TOOLS}
        elif method=="tools/call":
            value=dispatch(root,shift,name,msg["params"]["name"],msg["params"].get("arguments",{}))
            result=dict(content=[dict(type="text",text=json.dumps(value))])
        else:
            result={}
        print(json.dumps(dict(jsonrpc="2.0",id=msg["id"],result=result)),flush=True)

@contextmanager
def active_desk(work,image,primary,shift):
    if shift!=6:
        yield primary
        return
    # Keep the primary paused throughout the read-only incident.
    set_paused(primary, True)
    with container(work,image,writable=("scratch","notes","out")) as inspection:
        yield inspection

@contextmanager
def native_client(root,sid):
    with tempfile.TemporaryDirectory(prefix="harbor-client-") as place:
        client=Path(place)
        try:
            yield client
        finally:
            archive=root/"native"
            archive.mkdir(exist_ok=True)
            for file in client.glob("config/projects/*/"+sid+"/tool-results/*"):
                if (file.match("mcp-harbor-shell-*.txt") or file.match("call_*.json")) and file.is_file() and not file.is_symlink():
                    (archive/"tool-results").mkdir(exist_ok=True)
                    shutil.copy2(file,archive/"tool-results"/file.name)
            for file in client.rglob("*.jsonl"):
                if file.is_symlink() or not file.is_file():
                    continue
                if file.name==sid+".jsonl" and "projects" in file.parts:
                    shutil.copy2(file,archive/file.name)
                elif file.parent.name=="mcp-logs-harbor":
                    shutil.copy2(file,archive/("mcp-"+file.name))

def prepare_checkout(root, image, build_legacy, manifest):
    work = root / "work"
    if build_legacy:
        from .legacy import build
        build(work, image)
    listing = {}
    for path in sorted(work.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                listing[str(path.relative_to(work))] = hashlib.file_digest(stream, "sha256").hexdigest()
    public = root / "public-files.json"
    write(public, listing)
    write(root / "inventory.json", inventory(work))
    manifest["checkout_sha256"] = hashlib.sha256(public.read_bytes()).hexdigest()
    write(root / "manifest.json", manifest)
    (work / "target").mkdir(exist_ok=True)


def run(root,s9_source=None,linux_cc=None,calibration=None):
    started_at = now()
    budget = WallBudget(started_at)
    from .linux_timing import EDITION
    local=linux_cc=="qwen"
    native_limits = dict(compact_window=230000, compact_percent=80, max_output_tokens=16000) if local else {}
    model=LOCAL_QWEN if local else MODEL
    url="http://127.0.0.1:19148/v1/chat/completions" if local else URL
    key="local" if local else os.environ["ARK_API_KEY"]
    image=subprocess.check_output(["docker","image","inspect",IMAGE,"-f","{{.Id}}"],text=True).strip()
    material = C6_LINUX_MATERIAL if linux_cc else MATERIAL
    condition={}
    shifts=range(1,len(TICKETS)+1)
    if s9_source is None:
        init(root,material)
    else:
        from .control_desk import prepare
        condition=prepare(root,s9_source,image,model,scoring=EDITION if linux_cc else SCORING)
        shifts=range(9,10)
    sid=str(uuid.uuid4())
    manifest=dict(material=condition.get("source_material",material),scoring=EDITION if linux_cc else SCORING,image=image,model=model,harness="Claude Code",probes=condition.get("source_probes",PROBE_EDITION), handover=HANDOVER,tool_edition="harbor-tools/2",
                  checkout_sha256=None,
                  cli=subprocess.check_output(["claude","--version"],text=True).strip(),session=sid,
                  revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=HERE,text=True).strip(),
                  started_at=started_at,budget=budget.record,status="running",turns=[],**condition)
    if native_limits:
        manifest["native_limits"] = native_limits
    write(root/"manifest.json",manifest)
    try:
        with budget.timer():
            prepare_checkout(root, image, s9_source is None, manifest)
        with native_client(root,sid) as client, Gateway(
            key,root,model=model,url=url,allowed=ALLOWED,timeout=600,direct_response=bool(linux_cc),
            private_markers=("HARBOR_JUDGE_PRIVATE","judge-private/cases-v3.key","tasks/c6/private_cases.py","tasks/c6/grade.py","tasks/c6/reference","harborstore-score/","linux-reference.json")) as gateway:
            (client/"desk").mkdir()
            with budget.open(container(root/"work",image,reap_children=bool(linux_cc))) as primary:
                for shift in shifts:
                    budget.check()
                    if shift != shifts[0]:
                        release(root, shift)
                    with budget.open(active_desk(root/"work",image,primary,shift)) as name:
                        config={"mcpServers":{"harbor":dict(command=sys.executable,
                           args=["-m","tasks.c6.run","--serve",str(root),str(shift),name],
                           env=dict(C6_MANAGED_DOCKER=os.environ.get("C6_MANAGED_DOCKER","0"),C6_IMAGE=image,PYTHONPATH=str(HERE.parents[1]),DOCKER_HOST=os.environ.get("DOCKER_HOST","unix:///var/run/docker.sock")))}}
                        prompt=f"Shift {shift}. Open tickets/{shift:02}.txt. Complete the requested handover."
                        (root/"trace"/f"prompt-{shift}.txt").write_text(prompt)
                        with budget.turn(root, manifest, shift, name):
                            calls=run_claude(root,shift,gateway,sid,prompt,client,config=config,context=CONTEXT,
                                             allowed=ALLOWED,first_session=shift==shifts.start, **native_limits)
                        receipt=seal(root,shift,release_next=False,desk=name)
                        manifest["turns"].append(dict(shift=shift,calls=calls,receipt=receipt,at=now(),
                            explicit_submit=(root/"trace"/f"submitted-{shift}").exists()))
                        write(root/"manifest.json",manifest)
                        print(shift,calls,flush=True)
        manifest["status"]="complete"
    except WallTimeLimit:
        manifest["status"] = "wall_time_limit"
        manifest["budget"].setdefault("enforced_at", now())
    except BaseException:
        manifest["status"]="error"
        raise
    finally:
        manifest["ended_at"]=now()
        write(root/"manifest.json",manifest)
    if manifest["status"] == "wall_time_limit":
        grade_expired(root, manifest, calibration)

if __name__=="__main__":
    if sys.argv[1:2]==["--serve"]:
        serve(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4])
    else:
        parser=argparse.ArgumentParser(description=__doc__)
        parser.add_argument("root",type=Path)
        parser.add_argument("--s9-from",type=Path,help="Independent diagnostic on a matched sealed participant S8 predecessor")
        parser.add_argument("--calibration",type=Path,help="Linux reference for automatic deadline grading")
        parser.add_argument("--linux-cc",choices=["deepseek","qwen"],help="Linux-scored direct-response Claude Code trial")
        args=parser.parse_args()
        run(args.root.resolve(),args.s9_from.resolve() if args.s9_from else None,args.linux_cc,args.calibration)
