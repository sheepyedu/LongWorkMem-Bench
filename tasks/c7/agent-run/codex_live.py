"""Native Codex counterpart to the frozen Claude rollout; only a Docker shell is exposed."""
import hashlib,json,os,subprocess,sys,uuid
from pathlib import Path
from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn,native_usage
from live import LAB,SYSTEM,IMAGE,now,write,docker

MODEL="gpt-6.1-terra"
EFFORT="low"
SHELL=dict(name="rank_shell",description="Run a /bin/sh command in the persistent offline Linux project at /work, including multiline edits using heredocs. Each call starts at /work. Large output is truncated.",inputSchema=dict(type="object",properties=dict(command=dict(type="string")),required=["command"],additionalProperties=False))
def run(target):
    target.mkdir(parents=True,mode=0o700,exist_ok=False)
    trace=target/"trace";trace.mkdir();(target/"snapshots").mkdir()
    image=subprocess.check_output(["docker","image","inspect","--format","{{.Id}}",IMAGE],text=True).strip()
    name="rankterra-"+uuid.uuid4().hex[:12]
    m=dict(model=MODEL,effort=EFFORT,harness="Codex app-server",cli=subprocess.check_output(["codex","--version"],text=True).strip(),image=image,turns=[],started=now(),status="running")
    write(target/"manifest.json",m)
    docker("run","-d","--name",name,"--network","none","--cap-drop","ALL","--security-opt","no-new-privileges","--cpus","1","--memory","1250m","--memory-swap","1250m","--pids-limit","128","-e","OPENBLAS_NUM_THREADS=1","-e","OMP_NUM_THREADS=1","--entrypoint","sh",image,"-c","sleep 172800",stdout=subprocess.DEVNULL)
    try:
        with Client(target,MODEL,EFFORT) as client:
            m["session"]=client.start(SYSTEM,[SHELL],language="en")
            write(target/"manifest.json",m)
            for stage in range(1,6):
                ticket=LAB/"public/orders"/f"{stage:02}.md"
                prompt=ticket.read_text()+"\nRead /work/ORDERS.md and /work/DELIVERY.md for the shared API and packaging contract. A preview for this order is now in /work/previews/. Deliver this order in the workspace; it will be frozen at the end of your reply."
                docker("cp",ticket,name+":/work/current-order.md")
                docker("cp",LAB/"public/previews"/f"r{stage}.py",name+f":/work/previews/r{stage}.py")
                (trace/f"prompt-{stage}.txt").write_text(prompt)
                def call(tool,args):
                    if tool!="rank_shell" or set(args)!={"command"}: raise ValueError("unexpected tool")
                    cmd=args["command"];ts=now()
                    r=subprocess.run(["docker","exec","-w","/work",name,"sh","-c",cmd],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                    raw=r.stdout.decode(errors="replace")
                    shown=raw if len(raw)<=22000 else raw[:10000]+"\n[output clipped]\n"+raw[-10000:]
                    with (trace/f"tools-{stage}.jsonl").open("a") as f:f.write(json.dumps(dict(start=ts,end=now(),command=cmd,output=raw,shown=shown,exit=r.returncode),ensure_ascii=False)+"\n")
                    return dict(exit_code=r.returncode,output=shown)
                answer,usage=client.turn(stage,prompt,call)
                if recorded_turn(target,stage,client.thread,prompt,client.specs)!=answer:raise ValueError("native answer mismatch")
                snap=target/"snapshots"/f"r{stage}.tar.gz"
                with snap.open("wb") as f:docker("exec",name,"tar","czf","-","-C","/work",".",stdout=f)
                m["turns"].append(dict(turn=stage,stage=stage,attempts=[stage],session_usage_total=usage,freeze=now(),sha256=hashlib.file_digest(snap.open("rb"),"sha256").hexdigest()))
                write(target/"manifest.json",m)
                print("Terra frozen",stage,flush=True)
        write(target/"usage.json",native_usage(target,m))
        m['status']="complete"
    except BaseException as e:
        m.update(status="failed",error=str(e)[:1400]);raise
    finally:
        m["ended"]=now();write(target/"manifest.json",m)
        docker("rm","-f",name,stdout=subprocess.DEVNULL)
if __name__=="__main__":run(Path(sys.argv[1]).resolve())
