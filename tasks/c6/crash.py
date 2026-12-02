"""Replay operations observed by an independent VFS server and boot the actual failure images."""
from contextlib import ExitStack
import copy
import json
import os
from .managed import docker_run
from pathlib import Path
import subprocess
import time
import uuid
from .vfs import Disk
from .probes import commit,get,same

def crash_checks(t,image,volume):
    log=t.area.parent/"device-private"
    log.mkdir()
    name="harbor-device-"+uuid.uuid4().hex
    managed=os.environ.get("C6_MANAGED_DOCKER")=="1"
    socket="/tmp/harbor-device.sock" if managed else "/device/harbor.sock"
    import shutil
    code=log/"server"
    code.mkdir()
    for file in ("recorder.py","vfs.py","device.py","__init__.py"):
        shutil.copyfile(Path(__file__).with_name(file),code/file)
    argv=["docker","run","--rm","-d","--name",name,"--network","none","--read-only",
          "--cap-drop","ALL","--security-opt","no-new-privileges","--memory","96m",
          "-e","PYTHONPATH=/private","-e","PYTHONDONTWRITEBYTECODE=1",
          "-v",f"{code}:/private/tasks/c6:ro","-v",f"{log}:/log:rw"]
    argv.extend(["--tmpfs","/tmp:rw,size=8m"] if managed else ["-v",f"{volume}:/device:rw"])
    subprocess.run(docker_run(argv,image,["python3","-m","tasks.c6.recorder",socket,"/log/io.jsonl"]),check=True,stdout=subprocess.DEVNULL)
    with ExitStack() as resources:
        resources.callback(subprocess.run,["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        if managed:
            from .device_bridge import bridge
            from .runtime import execute
            for _ in range(100):
                if execute(name,["test","-S",socket])["status"]==0:
                    break
                time.sleep(.02)
            else:
                raise RuntimeError("Private VFS listener did not start")
            resources.enter_context(bridge(name,t.name,socket))
        for _ in range(100):
            if t.command(["test","-S",socket])["status"]==0:
                break
            time.sleep(.02)
        else:
            raise RuntimeError("VFS listener did not start")
        commands=[commit(("a",t.word(str(i))),("b",t.word(str(i)))) for i in range(1,19)]
        if t.shift==4:
            commands=[commit(("a",t.word("red")),("b",t.word("red"))),dict(op="index_start"),dict(op="index_step",limit=1),
                      commit(("a",t.word("blue")),("b",t.word("blue"))),dict(op="index_step",limit=20),dict(op="compact")]
        disk=Disk()
        count=0
        confirmed=None
        for i,query in enumerate(commands,1):
            result=t.command(["env","HARBOR_DEVICE="+socket,t.binary,"/tmp/volatile"],
                             (json.dumps(query)+"\n").encode())
            try:
                response=json.loads(result["stdout"])
            except ValueError:
                response=None
            lines=(log/"io.jsonl").read_text().splitlines() if (log/"io.jsonl").exists() else []
            possible=query["writes"][0]["value"] if query["op"]=="commit" else confirmed
            allowed={confirmed,possible}
            for j,line in enumerate(lines[count:],count):
                op,*args=json.loads(line)
                if op=="write":
                    args[-1]=bytes(args[-1])
                disk.execute(op,*args)
                tears=[0]
                if op=="write" and len(args[-1])>1:
                    tears.append(len(args[-1])//2)
                for tear in tears:
                    cut=copy.deepcopy(disk)
                    cut.power_loss(tear)
                    evaluate_cut(t,cut,f"cut{i}-{j}-{tear}",allowed)
            count=len(lines)
            if query["op"]=="commit":
                confirmed=possible
                cut=copy.deepcopy(disk)
                cut.power_loss()
                key="ack_survives" if t.shift==1 else "cutover_atomic"
                ok=evaluate_cut(t,cut,f"ack{i}",{confirmed},record=False)
                t.check(key,ok and result["status"]==0 and isinstance(response,dict) and response.get("committed") is True)
            elif t.shift==4:
                cut=copy.deepcopy(disk)
                cut.power_loss()
                ok=evaluate_cut(t,cut,f"step{i}",{confirmed},record=False)
                t.check("cutover_atomic",ok and isinstance(response,dict) and "error" not in response)

def evaluate_cut(t,disk,name,allowed,record=True):
    folder=t.area/name
    folder.mkdir()
    for f,data in disk.image().items():
        (folder/f).write_bytes(data)
    t.stage(name)
    queries=[get("a"),get("b")]
    if t.shift==4:
        queries.extend([dict(op="lookup",value=t.word("red")),dict(op="lookup",value=t.word("blue"))])
    rows=t.stream("/eval/"+name,*queries)
    ok=any(same(rows[0],dict(value=v)) and same(rows[1],dict(value=v)) and
           (t.shift==1 or all(same(row,{"keys":["a","b"] if v==color else []}) for row,color in zip(rows[2:],(t.word("red"),t.word("blue")))))
           for v in allowed)
    if record:
        t.check("atomic_failure" if t.shift==1 else "cutover_atomic",ok)
    return ok
