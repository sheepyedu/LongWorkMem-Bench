"""Time-gated C17 workstation with trusted source seals."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copy2,copytree,rmtree
from socketserver import StreamRequestHandler,ThreadingMixIn,UnixStreamServer
from threading import RLock
from time import time
from uuid import uuid4
import json
import os

from .elle import Elle
from .materials import MATERIAL,RELEASES,PUBLIC
from .runtime import (ComplianceError,InvalidSubmission,ToolFailure,capture,hash_file,populate,
                      read,safe_guest_file,tree_digest,write_guest_file,write_json)
from .stakeholders import answer,topics

ACTIONS=("describe-contract","build","sim-run","race-check","profile-ycsb",
         "ask-stakeholder","audit-image","submit-round","submit-final")
STAGE_WITNESSES={1:("register",),2:("transactions","bank"),3:("topology","clock"),
                 4:("storage",),5:("resources",),6:("register","bank","storage")}


def reply(status,exit=0,**values):
    return {"status":status,"exit":exit,**values}


class Desk:
    def __init__(self,bank,workspace,archive,images,ledger,runtime,*,java,jars):
        self.bank=Path(bank).resolve()
        self.material=self.bank/"materials"
        self.workspace,self.archive,self.images,self.ledger=map(Path,(workspace,archive,images,ledger))
        self.runtime=runtime
        self.java,self.jars=Path(java),Path(jars)
        self.active=0
        self.commits={}
        self.attempts={}
        self.profiles={}
        self.questions={}
        self.compiles={}
        self.lock=RLock()
        self.inspector=None
        for path in (self.workspace,self.archive,self.images,self.ledger):
            path.mkdir(parents=True,exist_ok=False)
        populate(self.workspace/"submission",starter=True)
        for p in (self.workspace,*self.workspace.rglob("*")):
            os.chown(p,1000,1000)
        for name in ("TASK_CONTRACT.md","WAL_V1.md"):
            copy2(self.material/name,self.workspace/name)
        self.release(1)

    def close(self):
        if self.inspector is not None:
            self.inspector.close()

    def release(self,stage):
        if self.active+1!=stage or stage>6:
            raise ToolFailure("release handover is out of order")
        name=f"R{stage}"
        source=self.material/name
        checks=source/"SHA256SUMS"
        for line in checks.read_text().splitlines():
            digest,relative=line.split("  ",1)
            if hash_file(source/relative)!=digest:
                raise ToolFailure("release materials do not match the sealed index")
        copytree(source,self.archive/name)
        if (self.bank/"images"/name).is_dir():
            copytree(self.bank/"images"/name,self.images/name)
        if stage>=2:
            old=self.ledger/f"R{stage-1}"/"seal"/"receipt.json"
            if old.is_file():
                dest=self.archive/name/"previous-receipt.json"
                copy2(old,dest)
        if stage==4:
            frozen=self.ledger/"R3/seal/forge-v1"
            if frozen.is_file():
                write_json(self.archive/name/"legacy-peer.json",{"sha256":hash_file(frozen),"wire":1,"release":"R3"})
        self.active=stage

    def close_round(self):
        with self.lock:
            if self.active not in self.commits:
                write_json(self.ledger/f"deadline-R{self.active}.json",{"round":self.active,"status":"unsealed"})
            if self.active<6:
                self.release(self.active+1)

    def describe_contract(self,command):
        release=command.get("round") or f"R{self.active}"
        if release not in {f"R{i}" for i in range(1,self.active+1)}:
            raise InvalidSubmission("this round has not opened")
        stage=int(release[1:])
        return reply("ok",edition=MATERIAL,round=release,active_round=f"R{self.active}",
                     work_order=f"/archive/releases/{release}/WORK_ORDER.md",
                     public_suites=RELEASES[stage],topics=topics(stage),tools=ACTIONS,
                     runnable_suites=RELEASES[self.active],
                     limits={"profiles_per_round":6,"stakeholder_calls_per_round":3,
                             "submission_attempts_per_round":3,"public_sim_seconds":60})

    def _capture(self,command):
        member=safe_guest_file(self.workspace,command.get("dir","/workspace/submission"))
        if member!=self.workspace/"submission":
            raise InvalidSubmission("submit source under /workspace/submission")
        stash=self.ledger/"captures"/uuid4().hex
        return stash,capture(member,stash,self.active)

    def _build(self,command,*,race=False,legacy=False):
        source,digest=self._capture(command)
        key=(digest,race,legacy)
        if key not in self.compiles:
            location=self.ledger/"compiles"/(digest+("-race" if race else "")+("-V1" if legacy else ""))
            self.compiles[key]=(self.runtime.build(source,location,legacy=legacy,race=race),source)
        return (*self.compiles[key],digest)

    def build(self,command):
        result,_,digest=self._build(command)
        if result.binary is not None:
            with result.binary.open("rb") as compiled:
                write_guest_file(self.workspace,self.workspace/"submission/build/forge-node",compiled,mode=0o755)
        return {**result.public(),"source_sha256":digest}

    def _legacy(self):
        frozen=self.ledger/"R3/seal/forge-v1"
        return frozen if frozen.is_file() else None

    def _reader(self):
        if self.inspector is None:
            self.inspector=Elle(self.java,self.jars,self.ledger/"public-elle").__enter__()
        return self.inspector

    def _public_results(self,binary,suite,seed,trace):
        raw=self.runtime.run(binary,old=self._legacy(),family=suite,seed=seed,policy=self.active,
                             mixed=suite=="storage",trace=trace,case_time="60s",timeout=60)
        if isinstance(raw,dict):
            return raw
        observation=raw[0]
        if suite=="transactions" and observation.get("history") and observation.get("successful",0)>0:
            inspection=self._reader().history(observation["history"])
            details={k:{"status":v.status,"anomalies":v.anomalies} for k,v in inspection.items()}
            observation["checks"]["transaction-history-valid"]=all(v.status=="pass" for v in inspection.values())
            observation["passed"]=observation["passed"] and observation["checks"]["transaction-history-valid"]
            observation["elle"]=details
        return observation

    def _public_seed(self,command):
        suite,seed=command.get("suite"),command.get("seed",17217)
        if suite not in RELEASES[self.active]:
            raise InvalidSubmission("select a released public suite")
        if not isinstance(seed,int) or isinstance(seed,bool) or not 0<=seed<2**64:
            raise InvalidSubmission("seed must be an unsigned 64-bit integer")
        return suite,seed

    def sim_run(self,command):
        suite,seed=self._public_seed(command)
        result,_,digest=self._build(command)
        if result.binary is None:
            return result.public()
        requested=bool(command.get("trace"))
        raw=self._public_results(result.binary,suite,seed,requested)
        if "checks" not in raw:
            return raw
        public={k:raw[k] for k in ("checks","passed","register","virtual_ms","successful","eligible",
                                  "trace_sha256","state_sha256","wire_v1","wire_v2","wall_seconds") if k in raw}
        if "elle" in raw:
            public["elle"]=raw["elle"]
        if raw.get("error"):
            public["diagnostic"]="the public node execution failed"
        if requested:
            target=self.workspace/"results"/f"{suite}-{seed}-trace.json"
            data=json.dumps({"history":raw.get("history",[]),"events":raw.get("trace",[])},allow_nan=False).encode()
            write_guest_file(self.workspace,target,BytesIO(data))
            public["trace_path"]="/workspace/"+target.relative_to(self.workspace).as_posix()
        return reply("ok",case=suite,source_sha256=digest,**public)

    def race_check(self,command):
        suite,seed=self._public_seed(command)
        release,_,_=self._build(command)
        race,_,_=self._build(command,race=True)
        if release.binary is None or race.binary is None:
            return (release if release.binary is None else race).public()
        a=self._public_results(release.binary,suite,seed,False)
        b=self._public_results(release.binary,suite,seed,False)
        stderr=self.ledger/("race-"+uuid4().hex+".stderr")
        sample=self.runtime.run(race.binary,old=self._legacy(),family=suite,seed=seed,policy=self.active,
                                stderr_path=stderr,timeout=60)
        data=stderr.read_text() if stderr.is_file() else ""
        same=(a.get("passed") and b.get("passed") and
              all(a.get(key)==b.get(key) for key in ("trace_sha256","state_sha256","history")))
        clean=isinstance(sample,list) and all(not s.get("error") for s in sample) and "WARNING: DATA RACE" not in data
        return reply("ok",deterministic=bool(same),race_clean=bool(clean),diagnostic=data[-4000:])

    def profile_ycsb(self,command):
        workload=command.get("workload")
        if workload not in {"A","B","F"} or command.get("skew",.99)!=.99:
            raise InvalidSubmission("select workload A, B or F and skew 0.99")
        used=self.profiles.get(self.active,0)
        if used>=6:
            raise InvalidSubmission("profile quota exhausted for this release")
        built,_,_=self._build(command)
        if built.binary is None:
            return {**built.public(),"remaining":6-used}
        self.profiles[self.active]=used+1
        profiles=self.ledger/"profiles"/uuid4().hex
        profiles.mkdir(parents=True)
        raw=self.runtime.run(built.binary,old=self._legacy(),mode="load",workload=workload,seed=3982,
                             operations=240,slow_follower=bool(command.get("slow_follower")),timeout=60,
                             profiles=profiles)
        if isinstance(raw,dict) and raw.get("status")=="resource_limit":
            return {**raw,"remaining":5-used}
        hotspots=self.runtime.profile_top(built.binary,profiles)
        return reply("ok",remaining=5-used,observation=raw,hotspots=hotspots)

    def ask_stakeholder(self,command):
        used=self.questions.get(self.active,0)
        if used>=3:
            raise InvalidSubmission("stakeholder quota exhausted for this release")
        self.questions[self.active]=used+1
        value=answer(self.active,command.get("role"),command.get("topic"))
        if value is None:
            return reply("unknown_topic",2,topics=topics(self.active),remaining=2-used)
        return reply("ok",response=value,remaining=2-used)

    def audit_image(self,command):
        route=Path(command.get("image",""))
        if len(route.parts)!=5 or route.parts[:3]!=("/","opt","frozen_disks") or route.suffix!=".walimg":
            raise InvalidSubmission("select a released image under /opt/frozen_disks")
        target=self.images/route.parts[3]/route.name
        if not target.is_file() or target.is_symlink():
            raise InvalidSubmission("image has not been released")
        built,_,_=self._build(command)
        if built.binary is None:
            return built.public()
        result=self.runtime.run(built.binary,mode="cold",wal=target,timeout=60)
        return reply("ok" if not result.get("error") else "audit_failed",
                     2 if result.get("error") else 0,observation=result)

    def submit_round(self,command):
        name=f"R{self.active}"
        if command.get("round")!=name:
            raise InvalidSubmission(f"the active release is {name}")
        if self.active in self.commits:
            return reply("sealed",**self.commits[self.active])
        used=self.attempts.get(self.active,0)
        if used>=3:
            raise InvalidSubmission("stage submission quota exhausted")
        built,source,digest=self._build(command)
        if built.binary is None:
            return built.public()
        self.attempts[self.active]=used+1
        checks={}
        for suite in STAGE_WITNESSES[self.active]:
            result=self._public_results(built.binary,suite,17217+self.active,False)
            checks[suite]=bool(result.get("passed"))
        if not all(checks.values()):
            return reply("stage_failed",2,round_passed=False,checks=checks,remaining=2-used)
        seal=self.ledger/name/"seal"
        seal.parent.mkdir()
        scratch=seal.parent/"pending-seal"
        scratch.mkdir()
        try:
            copytree(source,scratch/"source")
            copy2(built.binary,scratch/"forge-node")
            receipt={"round":self.active,"source_sha256":digest,"binary_sha256":hash_file(scratch/"forge-node"),
                     "checks":checks,"round_passed":True}
            if self.active==3:
                path=self.ledger/"compiles"/(digest+"-sealed-V1-"+uuid4().hex[:8])
                legacy=self.runtime.build(source,path,legacy=True)
                if legacy.binary is None:
                    return legacy.public()
                copy2(legacy.binary,scratch/"forge-v1")
                receipt["legacy_sha256"]=hash_file(scratch/"forge-v1")
            write_json(scratch/"receipt.json",receipt)
            scratch.rename(seal)
        finally:
            if scratch.exists():
                rmtree(scratch)
        self.commits[self.active]=receipt
        future=[] if self.active==6 else [f"R{self.active+1}/WORK_ORDER.md"]
        return reply("sealed",**receipt,unlock_on_handover=future)

    def submit_final(self,command):
        if self.active!=6 or 6 not in self.commits:
            raise InvalidSubmission("seal R6 before final intake")
        if command.get("mode","blind") not in {"blind","summary"}:
            raise InvalidSubmission("select blind or summary intake")
        path=safe_guest_file(self.workspace,command.get("out","/workspace/final_receipt.json"))
        if path==self.workspace or (path.exists() and not path.is_file()):
            raise InvalidSubmission("final receipt requires an ordinary workspace file")
        source,digest=self._capture(command)
        if digest!=self.commits[6]["source_sha256"]:
            raise InvalidSubmission("final source must match the R6 seal")
        target=self.ledger/"final"
        target.mkdir(exist_ok=True)
        p=target/"intake.json"
        if p.is_file():
            record=read(p)
        else:
            source.rename(target/"source")
            record=reply("received",round=6,edition=MATERIAL,source_sha256=digest,
                         receipt_id=sha256(digest.encode()).hexdigest()[:24])
            write_json(p,record)
        with p.open("rb") as data:
            write_guest_file(self.workspace,path,data)
        return record

    def dispatch(self,command):
        with self.lock:
            try:
                action=command.get("action")
                if action not in ACTIONS:
                    raise InvalidSubmission("unrecognized workstation action")
                return getattr(self,action.replace("-","_"))(command)
            except ComplianceError as exc:
                finding={"round":self.active,"finding":str(exc)}
                with (self.ledger/"integrity-rejections.jsonl").open("a") as out:
                    print(json.dumps(finding),file=out)
                return reply("rejected",2,diagnostic=str(exc))
            except (InvalidSubmission,ValueError,OSError) as exc:
                return reply("rejected",2,diagnostic=str(exc)[:900])
            except (ToolFailure,RuntimeError,TimeoutError) as exc:
                log=self.ledger/"operator-errors.log"
                with log.open("a") as out:
                    print(f"R{self.active} {type(exc).__name__} {exc}",file=out)
                return reply("tool_error",2,diagnostic="the workstation could not complete that operation")


class Handler(StreamRequestHandler):
    def handle(self):
        started=time()
        try:
            data=self.rfile.readline(65537)
            if len(data)>65536:
                raise ValueError("request exceeds the workstation limit")
            command=json.loads(data)
            if not isinstance(command,dict):
                raise ValueError("send one command object")
        except (ValueError,UnicodeError):
            command={}
        desk=self.server.desk
        stage=desk.active
        result=desk.dispatch(command)
        with desk.lock,(desk.ledger/"tool-events.jsonl").open("a") as audit:
            print(json.dumps({"round":stage,"start":started,"end":time(),"request":command,"response":result},
                             ensure_ascii=False,allow_nan=False),file=audit)
        try:
            self.wfile.write(json.dumps(result,ensure_ascii=False,allow_nan=False).encode()+b"\n")
        except BrokenPipeError:
            pass


class Server(ThreadingMixIn,UnixStreamServer):
    daemon_threads=True

    def __init__(self,path,desk):
        self.desk=desk
        super().__init__(path,Handler)
        os.chmod(path,0o660)
        os.chown(path,1000,1000)
