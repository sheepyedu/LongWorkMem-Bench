"""Persistent six-shift work area with separate, network-disabled OCI roles."""

import argparse
import base64
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from threading import Thread
import time

from .isolation_check import role_directory
from .oci import Container, ROLE_UID, SOCKET_DIR


def install_files(source,dest,owner):
    for path in sorted(source.rglob("*")):
        target=dest/path.relative_to(source)
        if path.is_symlink():
            raise ValueError("unexpected symbolic link in public delivery")
        if path.is_dir():
            target.mkdir(parents=True,exist_ok=True)
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
        if os.geteuid()==0:
            os.chown(target,ROLE_UID[owner],ROLE_UID[owner])


def dated_history(releases, target):
    """Restore the engineering archive available to each of the six signed releases."""
    target.mkdir()
    for shift in range(1, 7):
        archive = target / str(shift)
        archive.mkdir()
        for delivery in range(1, shift + 1):
            for name in ("archive", "inbox", "telemetry"):
                source = releases / str(delivery) / name
                if source.is_dir():
                    shutil.copytree(source, archive/name, dirs_exist_ok=True)


class Desk:
    def __init__(self,root,images,runtime,releases):
        self.root=Path(root).resolve()
        self.images=Path(images).resolve()
        self.runtime=Path(runtime).resolve()
        self.releases=Path(releases).resolve()
        self.root.mkdir(parents=True,exist_ok=False)
        self.root.chmod(0o711)
        self.shift_scratch = self.root / "shell-scratch"
        self.shift_scratch.mkdir()
        self.scratch = role_directory(self.shift_scratch / "1", "participant")
        self.workspace=role_directory(self.root/"workspace","participant")
        self.private=role_directory(self.root/"sim-private","host-sim")
        self.socket_dir=role_directory(self.root/"socket","host-sim",0o755)
        self.state=self.root/"runtime"
        self.state.mkdir()
        self.history=self.root/"history"
        dated_history(self.releases,self.history)
        for i in range(2,7):
            install_files(self.releases/str(i),self.private/"releases"/str(i),"host-sim")
        install_files(self.releases/"1",self.workspace,"participant")
        self.stack=ExitStack()

    def finish_shift(self, shift):
        """Close a still-open duty shift and bind its native turn to the accepted seal."""
        automatic = []
        if self.business("status")["round"] == shift:
            with closing(sqlite3.connect(self.private/"audit.sqlite")) as conn:
                deployed = conn.execute("SELECT 1 FROM receipts WHERE operation='deploy' AND round=?", (shift,)).fetchone()
            if not deployed:
                self.business("deploy", "--release", "plant_agent")
                automatic.append("deploy")
            self.business("seal")
            automatic.append("seal")
        if self.business("status")["round"] != shift+1:
            raise ValueError("unexpected number of frozen shifts")
        with closing(sqlite3.connect(self.private/"audit.sqlite")) as conn:
            seal, = conn.execute("SELECT chain_sha FROM receipts WHERE round=? AND operation='seal'", (shift,)).fetchone()
        return {"automatic": automatic, "seal_sha256": seal}

    def grant(self,shift):
        if type(shift) is not int or not 1 <= shift <= 6:
            raise ValueError("expected a commissioning shift from 1 through 6")
        target = self.shift_scratch / str(shift)
        if target != self.scratch:
            self.scratch = role_directory(target, "participant")
        if shift>1:
            # Install the newly granted stage inside the unprivileged participant
            # namespace. A previous shell can neither prefetch it nor redirect
            # file writes onto the host through a workspace symlink.
            delivery=self.releases/str(shift)
            batch={str(p.relative_to(delivery)):base64.b64encode(p.read_bytes()).decode()
                   for p in sorted(delivery.rglob("*")) if p.is_file()}
            script="""
import base64,json,os,sys,tempfile
from pathlib import Path
work=Path('/work')
for relative,encoded in json.load(sys.stdin).items():
    target=work/relative
    if not target.resolve().is_relative_to(work):
        raise ValueError('Handover path leaves the work area')
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
        f.write(base64.b64decode(encoded,validate=True))
    os.replace(f.name,target)
"""
            result=self.run(["python","-c",script],stdin=json.dumps(batch).encode())
            if result["exit_code"]:
                raise RuntimeError("Failed to install the granted work order")
        path=self.private/"shift-grant"
        tmp=path.with_suffix(".next")
        tmp.write_text(str(shift))
        tmp.replace(path)

    def __enter__(self):
        try:
            repo=Path(__file__).resolve().parents[2]
            log=self.stack.enter_context((self.root/"production.log").open("wb"))
            policy=subprocess.Popen([sys.executable,"-m","tasks.c8.production","--runtime",str(self.runtime),
                "--images",str(self.images),"--state",str(self.state),"--socket",str(self.private/"production.sock"),
                "--history",str(self.history)],cwd=repo,stdout=log,stderr=subprocess.STDOUT)
            self.stack.callback(self.stop,policy)
            self.ready(policy,self.private/"production.sock")
            hostlog=self.stack.enter_context((self.root/"host.log").open("wb"))
            host=self.stack.enter_context(Container(self.runtime,self.state,"host-sim",self.images/"host-sim",
                ["python","-m","host.service"],{"/private":(self.private,True),SOCKET_DIR:(self.socket_dir,True)},
                stdout=hostlog,stderr=subprocess.STDOUT))
            self.ready(host.process,self.socket_dir/"sim.sock")
            return self
        except BaseException:
            self.stack.close()
            raise

    @staticmethod
    def ready(process,socket_path):
        deadline=time.monotonic()+120
        while not socket_path.is_socket():
            if process.poll() is not None or time.monotonic()>deadline:
                raise RuntimeError(f"Service failed to create {socket_path.name}; inspect the run log")
            time.sleep(0.05)

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def __exit__(self,*_):
        self.stack.close()

    def run(self,argv,*,stdin=None,timeout=600,output_bytes=256*1024):
        if not isinstance(output_bytes,int) or not 1024<=output_bytes<=1024*1024:
            raise ValueError("output window must be between 1 KiB and 1 MiB per stream")
        def drain(pipe,result):
            with pipe:
                while chunk:=pipe.read(65536):
                    remaining=max(0,output_bytes-len(result["content"]))
                    result["content"].extend(chunk[:remaining])
                    result["size"]+=len(chunk)
        def feed(pipe):
            try:
                with pipe:
                    if stdin:
                        pipe.write(stdin)
            except BrokenPipeError:
                pass
        payloads=[{"content":bytearray(),"size":0} for _ in range(2)]
        with Container(self.runtime,self.state,"participant",self.images/"participant",argv,
                {"/work":(self.workspace,True),"/tmp":(self.scratch,True),SOCKET_DIR:(self.socket_dir,False)},stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE) as seat:
            readers=[Thread(target=drain,args=(pipe,result),daemon=True)
                     for pipe,result in zip((seat.process.stdout,seat.process.stderr),payloads)]
            writer=Thread(target=feed,args=(seat.process.stdin,),daemon=True)
            for worker in (*readers,writer):
                worker.start()
            try:
                seat.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                return {"exit_code":124,"stdout":"","stderr":"Participant command exceeded the clock limit"}
        for worker in (*readers,writer):
            worker.join(timeout=5)
            if worker.is_alive():
                raise RuntimeError("participant pipe stayed open after process termination")
        reply={"exit_code":seat.process.returncode}
        for name,result in zip(("stdout","stderr"),payloads):
            reply[name]=result["content"].decode(errors="replace")
            if result["size"]>output_bytes:
                reply[name+"_omitted_bytes"]=result["size"]-output_bytes
        return reply

    def business(self,*argv):
        call=self.run(["twin-cli",*argv])
        if call["exit_code"]:
            raise RuntimeError(call["stderr"]+call["stdout"])
        return json.loads(call["stdout"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","images","runtime","releases"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    with Desk(**vars(args)) as desk:
        for t in range(1,7):
            desk.grant(t)
            status=desk.business("status")
            if status["round"]!=t:
                raise RuntimeError("desk turn mismatch")
            zone=next(z for z,s in status["zones"].items() if s in ("open","last_shift"))
            plan=json.dumps({"window_id":"night","steps":6,"controls":{}}).encode()
            if desk.run(["sh","-c","cat > experiment.json"],stdin=plan)["exit_code"]:
                raise RuntimeError("failed to stage public experiment")
            probe=desk.business("probe","--zone",zone,"--plan","experiment.json","--out","receipt.json")
            prod=desk.business("deploy","--release","plant_agent")
            seal=desk.business("seal")
            print(json.dumps({"round":t,"probe":probe["completed_steps"],
                              "production":prod["production"]["steps"],"next_round":seal["next_round"]}),flush=True)


if __name__=="__main__":
    main()
