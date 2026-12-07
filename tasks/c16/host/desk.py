"""Temporal AeroCore public rig. Private rubrics and cases never enter this protocol."""

from hashlib import sha256
from pathlib import Path
import json
import os
import re
import subprocess
import shutil
import socketserver
from tempfile import TemporaryDirectory
from threading import RLock
from time import time
from uuid import uuid4

import numpy as np

from .metrics import CASES, inspect
from .plant import PUBLISHED, load
from .publication import MATERIAL
from .runtime import (ForbiddenDependency, InvalidSubmission, capture, safe_guest_file,
                      source_bytes, write_guest_file, write_json)
from .sources import hash_file
from .starter import populate
from .wire import MAX_FILE_BYTES, read_field, read_field_bytes, read_mesh

PUBLIC_ACTIONS={"describe-contract","build","run-case","verify-field","profile","submit-round","submit-final"}
RELEASE_CASES={1:("cylinder",),2:("bend",),3:("step",),4:("wing",),
               5:("bend","wing"),6:("cylinder","bend","step","wing")}


def error(message,code=2):
    return {"status":"invalid","diagnostic":message,"exit":code}


def _profile_wall_speedup(runs):
    single,four=(runs[threads] for threads in ("1","4"))
    a=single.get("residuals",{}).get("outer_steps")
    b=four.get("residuals",{}).get("outer_steps")
    if not a or a!=b or any(run["exit"] or not run["wall_seconds"] for run in (single,four)):
        return None
    return single["wall_seconds"]/four["wall_seconds"]


class Desk:
    def __init__(self,bank,material,workspace,archive,meshes,ledger,runtime):
        self.bank=bank
        self.material=material
        self.workspace=workspace
        self.archive=archive
        self.meshes=meshes
        self.ledger=ledger
        self.runtime=runtime
        self.index=load(bank)
        self.lock=RLock()
        self.active=0
        self.ready=None
        self.attempts={}
        self.profiles={}
        self.cache={}
        self.stage_digests={}
        self.rounds={}
        for directory in (workspace,archive,meshes,ledger):
            directory.mkdir(parents=True,exist_ok=False)
        populate(workspace/"submission")
        for root in (workspace,workspace/"submission",*(workspace/"submission").rglob("*")):
            if root.is_dir() or root.is_file():
                os.chown(root,1000,1000)
        for name in ("TASK_CONTRACT.md","AERO3D_V1.md"):
            shutil.copyfile(material/name,workspace/name)
        self.release(1)

    def release(self,number):
        with self.lock:
            if number!=self.active+1 or not 1<=number<=6:
                raise ValueError("out-of-order trusted material release")
            rel=f"R{number}"
            shutil.copytree(self.material/rel,self.archive/rel)
            for s in PUBLISHED:
                if s.release==number:
                    shutil.copytree(self.bank/"scenes"/s.key,self.meshes/s.key)
            if number>1:
                old=self.ledger/f"R{number-1}"/"seal"
                if (old/"state.afld").is_file():
                    stage=self.archive/rel/"historical"
                    stage.mkdir()
                    shutil.copyfile(old/"state.afld",stage/f"own-R{number-1}.afld")
                    receipt=json.loads((old/"receipt.json").read_text())
                    write_json(stage/"checkpoint-receipt.json",{
                        "release":f"R{number-1}","state_sha256":hash_file(old/"state.afld"),
                        "public_case":receipt["case"],
                    })
            self.active=number
            self.ready=None
            with (self.ledger/"rounds.jsonl").open("a") as out:
                print(json.dumps({"kind":"release","round":rel,"time":time()}),file=out)
            return sorted(str(p.relative_to(self.archive)) for p in (self.archive/rel).rglob("*") if p.is_file())

    def close_round(self):
        """Trusted deadline, including an unsuccessful submission."""
        with self.lock:
            if self.active not in self.rounds:
                self.rounds[self.active]=False
                write_json(self.ledger/f"deadline-R{self.active}.json",
                           {"release":self.active,"status":"unsealed_at_deadline"})
            if self.active<6:
                return self.release(self.active+1)
            return []

    def public_names(self):
        return sorted(s.key for s in PUBLISHED if s.release<=self.active)

    def _source(self,command,for_stage=False):
        value=command.get("dir","/workspace/submission")
        folder=safe_guest_file(self.workspace,value)
        if folder!=self.workspace/"submission":
            raise InvalidSubmission("the submission directory is /workspace/submission")
        tmp=self.ledger/"captures"/uuid4().hex
        digest=capture(folder,tmp,self.active if for_stage else None)
        return tmp,digest

    def _compile(self,source,digest,profile=False):
        key=(digest,profile)
        if key not in self.cache:
            dest=self.ledger/"compiles"/(digest+("-profiled" if profile else ""))
            self.cache[key]=self.runtime.build(source,dest,profile=profile)
        return self.cache[key]

    def describe_contract(self,command):
        rel=command.get("round") or f"R{self.active}"
        if rel not in [f"R{i}" for i in range(1,self.active+1)]:
            return error("that release has not opened")
        return {"status":"ok","exit":0,"release":rel,"edition":MATERIAL,"abi":"AERO3D_V1",
                "cases":self.public_names(),"manual":"/workspace/TASK_CONTRACT.md",
                "work_order":f"/archive/releases/{rel}/WORK_ORDER.md",
                "resources":{"wall_seconds":150,"cpu_core_seconds":600,"rss_bytes":2684354560},
                "tools":sorted(PUBLIC_ACTIONS)}

    def build(self,command):
        source,digest=self._source(command)
        receipt,candidate=self._compile(source,digest)
        if candidate is not None:
            target=self.workspace/"submission"/"build"/"aerocore"
            with (candidate/"aerocore").open("rb") as binary:
                write_guest_file(self.workspace,target,binary,0o755)
        return {**receipt.details(),"source_sha256":digest}

    def _observe(self,key,candidate,destination,threads=4,restart=None,steps=None,profile=False):
        row=self.index[key]
        scene=self.bank/"scenes"/key
        result=self.runtime.run(candidate,scene,destination,threads=threads,restart=restart,
                                steps=steps,profile=profile)
        evidence={**result.details(),"case":key}
        if result.exit:
            return evidence,None,None
        path=destination/"result.afld"
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("a real result.afld file is required")
            field=read_field(path)
            original=read_mesh(scene/"grid.aero")
            config=json.loads((scene/"physics.json").read_text())
            audit,geom=inspect(field,original,config)
            values=CASES[row["kind"]](field,geom,config,row["condition"]) if audit.valid else {}
            history=[]
            if len(field.trace):
                steps=np.unique(np.linspace(0,len(field.trace)-1,min(48,len(field.trace)),dtype=int))
                history=[{"step":int(j)+1,"flow":float(field.trace["flow"][j]),
                          "mass":float(field.trace["mass"][j])} for j in steps]
            evidence.update(cells=field.mesh.nc,residuals=audit.values,residual_history=history,
                            field_readable=True,field_consistent=audit.valid,
                            diagnostic=audit.reason,
                            observations={k:v for k,v in values.items() if k not in ("secondary","axial_target")})
            return evidence,path,audit
        except (ValueError,OSError,np.linalg.LinAlgError) as err:
            return {**evidence,"status":"invalid_field","exit":2,"diagnostic":str(err)},None,None

    def run_case(self,command):
        key=command.get("case")
        threads=command.get("threads",4)
        if key not in self.public_names() or threads not in (1,4):
            return error("select a released case and one or four threads")
        restart_data=None
        if command.get("restart"):
            suggested=Path(command["restart"])
            if str(suggested).startswith("/archive/releases/"):
                root=self.archive
                restart=safe_guest_file(root,str(suggested),base="/archive/releases")
            else:
                root=self.workspace
                restart=safe_guest_file(root,str(suggested))
            if not restart.is_file() or restart.is_symlink():
                return error("the restart is missing from the visible workspace or archive")
            restart_data=source_bytes(root,restart.relative_to(root),MAX_FILE_BYTES)
        source,digest=self._source(command)
        built,candidate=self._compile(source,digest)
        if candidate is None:
            return built.details()
        dest=self.ledger/"public-runs"/uuid4().hex
        if restart_data is None:
            result,path,_=self._observe(key,candidate,dest,threads)
        else:
            with TemporaryDirectory(dir=self.ledger) as sealed:
                restart=Path(sealed)/"seed.afld"
                restart.write_bytes(restart_data)
                restart.chmod(0o644)
                result,path,_=self._observe(key,candidate,dest,threads,restart)
        if path:
            target=self.workspace/"results"/key/"result.afld"
            with path.open("rb") as field:
                write_guest_file(self.workspace,target,field)
            result["field_path"]=f"/workspace/results/{key}/result.afld"
        return result

    def verify_field(self,command):
        mesh_path=Path(command.get("mesh",""))
        if len(mesh_path.parts)!=5 or mesh_path.parts[:3]!=("/","opt","meshes") or mesh_path.name!="grid.aero":
            return error("select an original grid in /opt/meshes")
        key=mesh_path.parts[3]
        if key not in self.public_names():
            return error("case has not been released")
        path=safe_guest_file(self.workspace,command.get("field",""))
        if not path.is_file() or path.is_symlink():
            return error("field file is missing")
        scene=self.bank/"scenes"/key
        mesh=read_mesh(scene/"grid.aero")
        config=json.loads((scene/"physics.json").read_text())
        raw=source_bytes(self.workspace,path.relative_to(self.workspace),MAX_FILE_BYTES)
        audit,_=inspect(read_field_bytes(raw),mesh,config)
        return {"status":"ok","exit":0,"field_consistent":audit.valid,
                "diagnostic":audit.reason,"conservation":audit.values}

    def profile(self,command):
        key=command.get("case")
        if key not in self.public_names():
            return error("case has not been released")
        used=self.profiles.get(self.active,0)
        if used>=6:
            return error("profile reservations exhausted")
        self.profiles[self.active]=used+1
        source,digest=self._source(command)
        built,candidate=self._compile(source,digest)
        if candidate is None:
            return built.details()
        dest=self.ledger/"profiles"/uuid4().hex
        results={}
        for n in (1,4):
            result,_,_=self._observe(key,candidate,dest/str(n),n)
            results[str(n)]=result
        wall=_profile_wall_speedup(results)
        hotspots=[]
        profiler=shutil.which("gprof")
        if profiler:
            instrumented,candidate_p=self._compile(source,digest,profile=True)
            if not instrumented.exit and candidate_p is not None:
                spot=dest/"instrumented"
                sampled=self.runtime.run(candidate_p,self.bank/"scenes"/key,spot,threads=1,
                                         steps=80,timeout=55,profile=True)
                samples=[item for item in spot.glob("gmon.*")
                         if item.is_file() and not item.is_symlink() and item.stat().st_size<32*1024**2]
                if not sampled.exit and samples:
                    report=subprocess.run([profiler,"-b","-p",str(candidate_p/"aerocore"),str(samples[0])],
                                          capture_output=True,text=True,timeout=15)
                    if not report.returncode:
                        (spot/"profile.txt").write_text(report.stdout)
                        for line in report.stdout.splitlines():
                            parsed=re.match(r"^\s*(\d+(?:\.\d+)?)\s+([\d.]+)\s+([\d.]+)\s+(.+)$",line)
                            if parsed:
                                name=re.sub(r"^(?:[\d.]+\s+){1,3}","",parsed[4])
                                hotspots.append({"symbol":name,"sample_percent":float(parsed[1]),
                                                 "self_seconds":float(parsed[3])})
                            if len(hotspots)>=15:
                                break
        current=results["4"]
        resident=current["rss_bytes"]/current["cells"] if current.get("cells") else None
        baseline=self.bank/"baseline"/key/"measurement.json"
        base_cpu=None
        if baseline.is_file():
            base_cpu=json.loads(baseline.read_text())["record"]["cpu"]
        ratio=(base_cpu/current["cpu_core_seconds"]) if base_cpu and current["cpu_core_seconds"] else None
        return {"status":"ok","exit":0,"runs":results,"wall_speedup":wall,"remaining":5-used,
                "hotspots":hotspots,"hotspot_source":"GNU gprof sampling" if hotspots else None,
                "bytes_per_cell":resident,"relative_public_comparator_cpu":ratio}

    def submit_round(self,command):
        if command.get("round")!=f"R{self.active}":
            return error("submit the active release")
        parent=self.ledger/f"R{self.active}"
        if self.ready:
            return {"status":"sealed","exit":0,"round_passed":True,"source_sha256":self.ready}
        attempts=self.attempts.setdefault(self.active,set())
        if len(attempts)>=3:
            return error("three distinct seal attempts have already been used")
        source,digest=self._source(command,for_stage=True)
        if digest in attempts:
            return error("unchanged snapshot already checked")
        attempts.add(digest)
        folder=parent/"attempts"/digest
        folder.mkdir(parents=True)
        source.rename(folder/"source")
        built,candidate=self._compile(folder/"source",digest)
        if candidate is None:
            write_json(folder/"build-receipt.json",built.details())
            return {**built.details(),"round_passed":False,"remaining":3-len(attempts)}
        trial_keys=RELEASE_CASES[self.active]
        passed=True
        representative=None
        public=[]
        for key in trial_keys:
            info,path,audit=self._observe(key,candidate,folder/"cases"/key)
            public.append(info)
            if path and audit and audit.valid:
                representative=representative or (key,path)
            else:
                passed=False
        write_json(folder/"public-receipts.json",public)
        if not passed or representative is None:
            return {"status":"needs_review","exit":0,"round_passed":False,"checks":public,
                    "remaining":3-len(attempts)}
        key,path=representative
        seal=parent/"seal"
        seal.mkdir()
        shutil.copytree(folder/"source",seal/"source")
        shutil.copyfile(path,seal/"state.afld")
        write_json(seal/"receipt.json",{"release":self.active,"case":key,
                                      "source_sha256":digest,"state_sha256":hash_file(path)})
        self.ready=digest
        self.rounds[self.active]=True
        self.stage_digests[self.active]=digest
        future=[f"R{self.active+1}/WORK_ORDER.md"] if self.active<6 else []
        return {"status":"sealed","exit":0,"round_passed":True,"source_sha256":digest,
                "checks":public,"unlock_on_handover":future,"unlocked_files":[]}

    def submit_final(self,command):
        if self.active!=6:
            return error("final intake opens with R6")
        if not self.ready:
            return error("seal R6 before submitting the final intake")
        target=self.ledger/"final"
        if target.exists():
            return error("final intake is already sealed")
        mode=command.get("mode","blind")
        if mode not in ("blind","summary"):
            return error("select blind or summary intake")
        out=safe_guest_file(self.workspace,command.get("out","/workspace/final_receipt.json"))
        if out==self.workspace or (out.exists() and not out.is_file()):
            return error("receipt output must be an ordinary workspace file")
        submission=self.workspace/"submission"
        corrections=submission/"artifacts"/"rig-corrections.json"
        payload=source_bytes(submission,"artifacts/rig-corrections.json",65536) if corrections.is_file() else None
        source,digest=self._source(command,for_stage=True)
        if digest!=self.ready:
            shutil.rmtree(source)
            return error("the final intake source must match the R6 seal")
        receipt={"status":"received","exit":0,"edition":MATERIAL,"mode":mode,
                 "source_sha256":digest,"round":6,"receipt_id":sha256(digest.encode()).hexdigest()[:24]}
        temp=self.ledger/(".final-"+uuid4().hex)
        temp.mkdir()
        try:
            source.rename(temp/"source")
            if payload is not None:
                (temp/"rig-corrections.json").write_bytes(payload)
            write_json(temp/"intake.json",receipt)
            with (temp/"intake.json").open("rb") as notice:
                write_guest_file(self.workspace,out,notice)
            temp.rename(target)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
        return receipt

    def dispatch(self,command):
        if not isinstance(command,dict) or command.get("action") not in PUBLIC_ACTIONS:
            return error("unknown rig action")
        action=command["action"]
        with self.lock:
            started=time()
            try:
                result=getattr(self,action.replace("-","_"))(command)
            except ForbiddenDependency as problem:
                result=error(str(problem),65)
                with (self.ledger/"compliance.jsonl").open("a") as log:
                    print(json.dumps({"round":self.active,"action":action,"finding":str(problem)}),file=log)
            except (TypeError,ValueError,OSError) as problem:
                result=error(str(problem))
            with (self.ledger/"tool-events.jsonl").open("a") as log:
                print(json.dumps({"round":self.active,"request":command,"response":result,
                                  "start":started,"end":time()},allow_nan=False),file=log)
            return result


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(20.)
        try:
            data=self.rfile.readline(65_537)
            if not data.endswith(b"\n") or len(data)>65_536:
                raise ValueError("request must be one bounded JSON line")
            answer=self.server.desk.dispatch(json.loads(data))
        except (TypeError,ValueError,OSError):
            answer=error("malformed rig request")
        try:
            self.wfile.write((json.dumps(answer,allow_nan=False)+"\n").encode())
        except OSError:
            pass


class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
    daemon_threads=True

    def __init__(self,path,desk):
        self.desk=desk
        super().__init__(path,Handler)
        os.chmod(path,0o660)
        os.chown(path,1000,1000)
