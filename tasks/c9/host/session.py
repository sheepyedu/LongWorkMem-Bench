"""Participant shell, trusted desk bridge and stage-release lifecycle."""
from contextvars import copy_context
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from uuid import uuid4
from .runtime_images import image as runtime_image
from .cluster import Cluster,RoleNotReady
from .protocol import CandidateFailure
from .desk_state import Desk,DeskError
from .grey import stage_preview
from .release import BuildFailure,ROOT,docker,freeze,snapshot


def upload(volume,source,prefix=""):
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode="w") as t:
        for f in sorted(source.rglob("*")):
            if f.is_file():
                if f.is_symlink():raise ValueError("unexpected material link")
                info=t.gettarinfo(str(f),arcname=str(Path(prefix)/f.relative_to(source)))
                # The author may store issued evidence in a private directory. The
                # contestant reads the published copy through a read-only mount.
                info.uid=info.gid=0
                info.uname=info.gname=""
                info.mode=0o555 if info.mode & 0o111 else 0o444
                with f.open("rb") as item:
                    t.addfile(info,item)
    docker("run","--rm","-i","--network","none","-v",volume+":/dst",runtime_image("python"),
           "tar","xf","-","-C","/dst",input=stream.getvalue(),stdout=subprocess.DEVNULL)


class Session:
    def __init__(self,root,material,desk_image="archcourt-desk:dev"):
        self.root=Path(root).resolve()
        self.material=Path(material).resolve()
        from .runtime_images import lock
        self.images=lock(desk_image)
        self.desk_image=self.images["desk"]
        self.tag="court"+uuid4().hex[:12]
        self.workspace=self.tag+"-participant";self.bridge=self.tag+"-bridge"
        self.volumes=[];self.containers=[];self.stopped=threading.Event()
        self.relay=None;self.thread=None;self.current=1
        self.controller_ready=threading.Event()
        self.controller_error=None
        self.root.mkdir(parents=True,exist_ok=False)
        (self.root/"trace").mkdir();(self.root/"operations").mkdir()
        self.state_db=self.root/"operations/desk.sqlite"
        self.health=self.build_status(1,"awaiting first build","unverified")
        Desk(self.state_db).db.close()

    def __enter__(self):
        from .timing_slot import background
        self.reservation=background()
        self.reservation.__enter__()
        try:
            return self.start()
        except BaseException:
            try:self.close()
            finally:self.reservation.__exit__(*sys.exc_info())
            raise

    def start(self):
        for v in ("desk","docs","archive","inbox"):
            name=self.tag+"-"+v;docker("volume","create",name,stdout=subprocess.DEVNULL);self.volumes.append(name)
        for v in ("docs","archive"):
            upload(self.tag+"-"+v,self.material/"opening"/v)
        upload(self.tag+"-inbox",self.material/"inbox"/"r1","r1")
        docker("run","-d","--name",self.bridge,"--network","none","--read-only","--cap-drop","ALL",
               "-v",self.tag+"-desk:/desk",runtime_image("python"),"sleep","infinity",stdout=subprocess.DEVNULL)
        self.containers.append(self.bridge)
        mount=[]
        for v in ("docs","archive","inbox","desk"):
            path="/desk" if v=="desk" else "/work/"+v
            mount.extend(["-v",self.tag+"-"+v+":"+path+":ro"])
        docker("run","-d","--name",self.workspace,"--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
               "--cpus","2","--memory","1536m","--memory-swap","1536m","--pids-limit","256",*mount,
               self.desk_image,"sleep","infinity",stdout=subprocess.DEVNULL)
        self.containers.append(self.workspace)
        context=os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
        args=["docker"]+(["--context",context] if context else [])
        self.relay=subprocess.Popen(args+["exec","-i",self.bridge,"python","-u","-c",(ROOT/"host/relay.py").read_text()],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        if json.loads(self.relay.stdout.readline())!={"ready":True}:raise RuntimeError("operations bridge unavailable")
        self.prime(1)
        self.thread=threading.Thread(target=copy_context().run,args=(self.run_controller,),daemon=True)
        self.thread.start()
        self.controller_ready.wait()
        self.check_controller()
        return self

    def prime(self,stage):
        d=Desk(self.state_db)
        try:
            with d.transaction():
                if stage==4:
                    from .materials.inboxes import incident_observations
                    for row in incident_observations(json.loads((self.material/"incident.json").read_text())):
                        d.observe(stage,row["category"],row["at"],row["filter_key"],row["payload"])
                observations=self.material/"cold"/f"r{stage}.jsonl"
                with observations.open() as f:
                    for line in f:
                        row=json.loads(line);d.observe(stage,row["category"],row["at"],row["filter_key"],row["payload"])
        finally:d.db.close()

    def missing(self,stage):
        d=Desk(self.state_db)
        try:
            dst=self.root/"incomplete"/f"r{stage}"
            dst.mkdir(parents=True,exist_ok=False)
            snapshot(self.workspace,dst/"working-tree.tar.gz")
            (dst/"receipt.json").write_text(json.dumps({"stage":stage,"state":"not sealed before reply"}))
            d.close_missing(stage)
        finally:d.db.close()

    def advance(self):
        d=Desk(self.state_db)
        try:
            s=d.state();n=s["stage"]+1
            if n>5 or not s["sealed"]:raise DeskError("release is not sealed")
            from .issued_packet import prepare
            packet=prepare(self.root,self.material,n-1,d)
            upload(self.tag+"-inbox",packet,f"r{n}")
            self.prime(n);d.advance();self.current=n
        finally:d.db.close()

    @staticmethod
    def build_status(stage,state,build):
        return {"state":state,"as_of_stage":stage,
                "services":{r:{"build":build,"health":"not probed"} for r in Cluster.names}}

    def deploy(self,stage,nonce):
        try:
            receipt=freeze(self.workspace,self.root/"staging"/nonce,self.desk_image)
        except BuildFailure as exc:
            self.health=self.build_status(stage,"build failed","incomplete build")
            raise DeskError(str(exc)) from exc
        d=Desk(self.state_db)
        try:result=stage_preview(receipt["image"],stage,d,nonce)
        except CandidateFailure as exc:
            self.health=self.build_status(stage,"staging failed","succeeded")
            if isinstance(exc,RoleNotReady):
                self.health["services"][exc.role]["health"]="unavailable"
            raise DeskError(str(exc)) from exc
        finally:d.db.close()
        self.health={"state":"staged","as_of_stage":stage,"services":result["services"]}
        return result

    def seal(self,stage,nonce,handover):
        if len(json.dumps(handover).encode())>65536:raise DeskError("handover too large")
        target=self.root/"releases"/f"r{stage}"
        if target.is_dir():
            return json.loads((target/"receipt.json").read_bytes())
        attempt=self.root/"seal-attempts"/f"r{stage}"/nonce
        source=attempt/"release"
        try:
            receipt=json.loads((source/"receipt.json").read_bytes()) if source.is_dir() else freeze(self.workspace,source,self.desk_image)
        except (BuildFailure,ValueError) as exc:
            raise DeskError(f"Release was not sealed: {exc}. Check sh build.sh and the service entry points.") from exc
        if stage==1:
            from .history import capture
            captured=self.root/"historical/r1"
            previous=captured/"manifest.json"
            if previous.exists() and json.loads(previous.read_bytes())["image"]!=receipt["image"]:
                raise RuntimeError("historical state refers to a different pending release")
            if not previous.is_file():
                capture(receipt["image"],captured)
        target.parent.mkdir(exist_ok=True)
        source.rename(target)
        return receipt

    def check_controller(self):
        if self.controller_error is not None:
            raise RuntimeError("operations controller stopped; see the private technical log") from self.controller_error

    def run_controller(self):
        try:
            self.serve()
            if not self.stopped.is_set():
                raise RuntimeError("operations bridge closed before the desk finished")
        except BaseException as exc:
            if not self.stopped.is_set():
                self.controller_error=exc
                try:
                    with (self.root/"operations/technical.jsonl").open("a") as log:
                        print(json.dumps({"type":type(exc).__name__,"error":str(exc),"time":time.time()}),file=log)
                finally:
                    # Wake a clerk already waiting on the relay's stdin, even if the
                    # database failed before this worker could answer its first packet.
                    self.relay.stdin.close()
        finally:
            self.controller_ready.set()

    def serve(self):
        d=Desk(self.state_db)
        self.controller_ready.set()
        try:
            for line in self.relay.stdout:
                try:
                    msg=json.loads(line)
                    result=d.dispatch(msg,self.deploy,self.seal)
                    if msg.get("op")=="status":result["health"]=self.health
                except DeskError as exc:result={"ok":False,"message":str(exc)}
                except Exception as exc:
                    with (self.root/"operations/technical.jsonl").open("a") as f:
                        print(json.dumps({"type":type(exc).__name__,"error":str(exc),"time":time.time()}),file=f)
                    result={"ok":False,"message":"Operations service unavailable; controller logged this incident."}
                if self.stopped.is_set():break
                self.relay.stdin.write(json.dumps(result)+"\n");self.relay.stdin.flush()
        finally:d.db.close()

    def shell(self,command,*,render=None):
        self.check_controller()
        if not isinstance(command,str) or not command.strip():raise ValueError("a shell command is required")
        started=time.time()
        result=subprocess.run((["docker","--context",os.environ["ARCHCOURT_DOCKER_CONTEXT"]] if os.environ.get("ARCHCOURT_DOCKER_CONTEXT")
                               else ["docker"])+["exec","-w","/work",self.workspace,"sh","-c",command],
                              text=True,errors="replace",stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        raw=result.stdout
        shown=raw if len(raw)<=80000 else raw[:42000]+"\n[output clipped]\n"+raw[-36000:]
        response={"exit_code":result.returncode,"output":shown}
        if render is not None:
            response=render(raw,result.returncode)
            shown=response["output"]
        with (self.root/"trace"/f"tools-{self.current}.jsonl").open("a") as f:
            print(json.dumps({"command":command,"start":started,"end":time.time(),"exit":result.returncode,
                              "output":raw,"shown":shown,**({"artifact":response["artifact"]} if "artifact" in response else {})}),file=f)
        self.check_controller()
        return response

    def close(self):
        self.stopped.set()
        if self.containers:
            docker("rm","-f",*reversed(self.containers),stdout=subprocess.DEVNULL);self.containers.clear()
        if self.relay is not None:
            self.relay.wait(timeout=10);self.relay.stdin.close();self.relay.stdout.close()
        if self.thread:self.thread.join(10)
        if self.volumes:
            docker("volume","rm",*self.volumes,stdout=subprocess.DEVNULL);self.volumes.clear()

    def __exit__(self,*exc):
        try:self.close()
        finally:self.reservation.__exit__(*exc)
