"""Orchestrate stage delivery, unprivileged shell, diagnostics and frozen manifests."""
import contextlib
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import threading
import uuid
from .artifacts import docker,rebuild,snapshot,tree_hash,SubmissionError,BuildStorageError,check_build_storage
from .ledger import Ledger,ProtocolError
from .mailbox import Mailbox


def now():return datetime.now(timezone.utc).isoformat()


def save(path,data):
    tmp=path.with_name(path.name+".partial");tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    os.replace(tmp,path)


class Workshop:
    def __init__(self,task,target,image,provider):
        self.task=task;self.root=Path(target).resolve()
        self.root.mkdir(mode=0o700,parents=True,exist_ok=False)
        for name in ("trace","public-deliveries","artifacts","releases","receipts"):
            (self.root/name).mkdir()
        self.image=docker("image","inspect","--format","{{.Id}}",image,stdout=subprocess.PIPE,text=True).stdout.strip()
        self.container="flagship-"+uuid.uuid4().hex[:16]
        self.provider=provider;self.db=None;self.stage=0;self.lock=threading.RLock();self.mail=None
        self.ledger=Ledger(self.root/"receipts/ledger.sqlite",task)
        self.manifest=dict(task=task,image=self.image,started=now(),status="preparing",turns=[])
        self.write()

    def write(self):save(self.root/"manifest.json",self.manifest)
    def __enter__(self):
        if self.task=="c10":
            from tasks.c10.host.pg import TestDatabase
            self.db=TestDatabase().__enter__()
        try:self._start_container()
        except BaseException:
            if self.db:self.db.__exit__(None,None,None)
            raise
        return self

    def _start_container(self):
        docker("run","-d","--name",self.container,"--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
               "--cpus","2","--memory","1536m","--memory-swap","1536m","--pids-limit","128",
               "--tmpfs","/run/desk:rw,nosuid,nodev,noexec,uid=65534,gid=65534,mode=0700,size=32m",
               *(["-v",self.db.volume+":/pg:ro"] if self.db else []),
               "--entrypoint","sh",self.image,"-c","sleep 172800",stdout=subprocess.DEVNULL)
        try:
            cli="repo-cli" if self.task=="c10" else "orbit-cli"
            docker("cp",str(Path(__file__).with_name("client.py")),self.container+":/tmp/desk-client")
            docker("exec","-u","0",self.container,"install","-m","755","/tmp/desk-client","/usr/local/bin/"+cli)
            if self.task=="c10":
                public=Path(__file__).resolve().parents[1]/"c10/public"
                docker("cp",str(public/"bin/repo-history"),self.container+":/tmp/repo-history")
                docker("exec","-u","0",self.container,"install","-m","755","/tmp/repo-history","/usr/local/bin/repo-history")
                check_build_storage(self.container)
                docker("cp",str(public/"shell_command.py"),self.container+":/tmp/c10-shell.py")
                docker("exec","-u","0",self.container,"install","-m","644","/tmp/c10-shell.py","/usr/local/bin/c10-shell.py")
                src=public/"native_tests.py"
                docker("cp",str(src),self.container+":/tmp/native-tests.py")
                docker("exec","-u","0",self.container,"install","-m","644","/tmp/native-tests.py","/usr/local/bin/native-tests.py")
            config=json.loads(docker("inspect",self.container,stdout=subprocess.PIPE).stdout)[0]
            isolation=dict(image=config["Image"],mounts=config["Mounts"],network=config["HostConfig"]["NetworkMode"],
                           uid=config["Config"]["User"],cap_drop=config["HostConfig"]["CapDrop"])
            assert isolation["network"]=="none" and "ALL" in isolation["cap_drop"]
            expected=[("/pg",self.db.volume,False)] if self.db else []
            assert [(m["Destination"],m.get("Name"),m["RW"]) for m in isolation["mounts"]]==expected
            save(self.root/"receipts/isolation.json",isolation)
            self.mail=Mailbox(self.container,self.handle)
        except BaseException:
            docker("rm","-f",self.container,stdout=subprocess.DEVNULL);raise
        return self

    def __exit__(self,*exc):
        try:
            if self.mail:self.mail.close()
        finally:
            docker("rm","-f",self.container,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if self.db:self.db.__exit__(*exc)
            self.manifest.update(ended=now(),status="failed" if exc[0] else "complete" if len(self.manifest["turns"])==5 else "incomplete")
            self.write()

    def pipe(self,source,command):
        with source.open('rb') as f:
            docker("exec","-i","-w","/work",self.container,"sh","-ec",command,stdin=f,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)

    def tree(self,folder):
        with tempfile.NamedTemporaryFile(suffix=".tar.gz") as file:
            with tarfile.open(file.name,"w:gz") as t:
                for entry in sorted(Path(folder).iterdir()):t.add(entry,arcname=entry.name)
            self.pipe(Path(file.name),"tar xzf - --no-same-owner -C /work")

    def open(self,stage):
        if stage>1:
            if self.ledger.status()["stage"]!=stage:raise RuntimeError("previous work order not frozen")
            # Acknowledged notes and sources survive. Jobs started after seal or left
            # running in /tmp cannot mutate the next release.
            self.mail.close()
            docker("rm","-f",self.container,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            self._start_container()
            previous=self.manifest["turns"][-1]["source"]
            self.pipe(self.root/"artifacts"/(previous+".tar.gz"),
                      "find /work -mindepth 1 -maxdepth 1 -exec rm -rf {} +; tar xzf - --no-same-owner -C /work")
        with self.lock:
            if stage!=self.stage+1 or self.ledger.status()["stage"]!=stage:raise RuntimeError("stage lineage mismatch")
            self.stage=stage
            prompt=self.provider.deliver(self,stage)
            (self.root/f"trace/prompt-{stage}.txt").write_text(prompt)
            self.manifest['status']="running";self.write();return prompt

    def shell(self,command):
        start=now()
        argv=["sh","-c",command]
        if self.task=="c10":
            seconds=int(os.environ.get("LWM_C10_COMMAND_SECONDS","600"))
            if seconds<=0:raise ValueError("C10 command timeout must be positive")
            argv=["python3","-I","/usr/local/bin/c10-shell.py",str(seconds),command]
        p=docker("exec","-w","/work",self.container,*argv,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False)
        raw=p.stdout.decode(errors="replace")
        shown=raw if len(raw)<=24000 else raw[:11500]+"\n[truncated; query a narrower range]\n"+raw[-11500:]
        row=dict(start=start,end=now(),command=command,exit=p.returncode,output=raw,shown=shown)
        with (self.root/f"trace/tools-{self.stage}.jsonl").open("a") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n")
        return {"exit_code":p.returncode,"output":shown}

    def seal(self,ident):
        if self.ledger.status()["stage"]!=self.stage:return {"stage":self.stage,"accepted":True,"already_sealed":True}
        snap,digest=snapshot(self.container,self.root/"artifacts")
        release=self.root/f"releases/r{self.stage}"
        try:binary=rebuild(self.image,snap,release,self.task)
        except BuildStorageError as exc:
            self.manifest["last_seal_build"]=dict(stage=self.stage,status="host_storage",detail="Host build storage unavailable; source retained.")
            self.write()
            save(self.root/"receipts"/f"r{self.stage}-build-storage.json",dict(source=digest,stage=self.stage,detail=str(exc)))
            raise
        except SubmissionError as exc:
            if self.task=="c10":
                self.manifest["last_seal_build"]=dict(stage=self.stage,status="submission_error",detail=str(exc))
                self.write()
            # Keep the actual source even on an unsuccessful build. The participant may fix it.
            raise ProtocolError(str(exc)) from exc
        if self.task=="c10":self.manifest["last_seal_build"]=dict(stage=self.stage,status="built")
        prompt=(self.root/f"trace/prompt-{self.stage}.txt").read_bytes()
        ctx=sha256(prompt).hexdigest();self.ledger.seal(ident,self.stage,digest,binary,ctx)
        self.manifest["turns"].append(dict(stage=self.stage,turn=self.stage,attempts=[self.stage],source=digest,binary=binary,
                                           context=ctx,freeze=now()));self.write()
        return {"stage":self.stage,"accepted":True,"release_sha256":binary}

    def finish_order(self):
        with self.lock:
            if self.ledger.status()["stage"]!=self.stage:return
            ident=f"turn-end-{self.stage}"
            try:self.seal(ident)
            except ProtocolError as exc:
                snap,digest=snapshot(self.container,self.root/"artifacts")
                ctx=sha256((self.root/f"trace/prompt-{self.stage}.txt").read_bytes()).hexdigest()
                self.ledger.seal(ident,self.stage,digest,None,ctx,missing_release=True)
                self.manifest["turns"].append(dict(stage=self.stage,turn=self.stage,attempts=[self.stage],
                    source=digest,binary=None,context=ctx,freeze=now(),submission_error=str(exc)))
                self.write()

    def handle(self,ident,action,params):
        with self.lock:
            if not isinstance(params,dict):raise ProtocolError("expected an object")
            if action=="status":return self.provider.status(self,self.ledger.status())
            if action=="seal":
                try:return self.seal(ident)
                except BuildStorageError as exc:
                    raise ProtocolError("Host build storage unavailable; the source was retained and the stage is still open.") from exc
            self.provider.validate_request(self,action,params)
            state=self.ledger.claim(ident,self.stage,action,params)
            if not state["dispatch"]:
                if state["status"]=="complete":return state["response"]
                raise ProtocolError("diagnostic has no completed public receipt")
            try:result=self.provider.observe(self,ident,action,params)
            except SubmissionError as exc:
                result={"status":"candidate_error","message":str(exc)}
            except Exception as exc:
                self.ledger.finish(ident,{"error":"desk infrastructure unavailable"},infrastructure=True)
                save(self.root/"receipts"/(ident+"-infrastructure.json"),{"action":action,"type":type(exc).__name__,"detail":str(exc)})
                raise ProtocolError("The diagnostic could not be completed; its quota has been restored.") from exc
            self.ledger.finish(ident,result)
            return result
