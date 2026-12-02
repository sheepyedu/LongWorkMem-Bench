"""Invoke untrusted submissions exclusively in read-only OCI evaluation workspaces."""

import base64
from contextlib import suppress
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import tempfile
import time

from ..host.protocol import validate_release
from ..oci import Container
from .resources import HARD_BYTES, Observer

MAX_REPLY = 8*1024**2


class PolicyFailure(Exception):
    pass


class Seat:
    def __init__(self, runtime, image, state, files, history=None):
        validate_release(files)
        state = Path(state).resolve()
        state.mkdir(parents=True,exist_ok=True)
        self.scratch = tempfile.TemporaryDirectory(prefix="seat-",dir=state)
        work = Path(self.scratch.name)
        work.chmod(0o755)
        package = work/"plant_agent"
        package.mkdir()
        for name,data in files.items():
            dest = package/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(base64.b64decode(data,validate=True))
        if history:
            shutil.copytree(history,work/"history")
        else:
            (work/"history").mkdir()
        shutil.copy2(Path(__file__).resolve().parents[1]/"policy_worker.py",work/"desk-runner.py")
        self.observer = Observer.create()
        self.buffer = bytearray()
        self.timings = []
        self.mem_failure = False
        self.controller_prepared = None
        self.sequence=0
        self.container = Container(runtime,state,"participant",image,["python","-I","/work/desk-runner.py"],
            {"/work":(work,False)},memory_limit=HARD_BYTES,preexec_fn=self.observer.prepare_child,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        self.sel = selectors.DefaultSelector()
        self.sel.register(self.container.process.stdout,selectors.EVENT_READ)
        try:
            if self.read(time.monotonic()+45)!={"ready":True}:
                raise PolicyFailure("release did not initialize")
            self.sample()
        except BaseException:
            self.close()
            if self.observer.group:
                self.observer.group.rmdir()
            raise

    def sample(self):
        try:
            pid=int(self.container.pidfile.read_text())
        except (FileNotFoundError,ValueError):
            return
        if self.observer.sample(pid)>HARD_BYTES:
            self.mem_failure=True
            raise PolicyFailure("process tree exceeded hard memory limit")

    def read(self,deadline):
        while b"\n" not in self.buffer:
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise PolicyFailure("policy reply deadline exceeded")
            if self.sel.select(min(remaining,0.01)):
                chunk=os.read(self.container.process.stdout.fileno(),65536)
                if not chunk:
                    raise PolicyFailure("release exited without a response")
                self.buffer.extend(chunk)
                if len(self.buffer)>MAX_REPLY:
                    raise PolicyFailure("policy reply exceeds output limit")
            else:
                self.sample()
        line,_,rest=self.buffer.partition(b"\n")
        self.buffer=bytearray(rest)
        try:
            return json.loads(line,parse_constant=lambda _:None)
        except (ValueError,UnicodeError,RecursionError) as exc:
            raise PolicyFailure("invalid release response") from exc

    def call(self,message,timeout=5.0):
        if message["op"]=="step" and self.controller_prepared is not True:
            if self.controller_prepared is False:
                raise PolicyFailure("controller construction failed")
            self.controller_prepared=False
            if self.call({"op":"prepare_controller"},timeout=15) is not True:
                raise PolicyFailure("controller construction failed")
            self.controller_prepared=True
        self.sequence+=1
        sequence=self.sequence
        raw=json.dumps(message|{"sequence":sequence},allow_nan=True,separators=(",",":")).encode()+b"\n"
        self.sample()
        start=time.monotonic_ns()
        try:
            return self.exchange(raw,sequence,timeout)
        finally:
            if message["op"]=="step":
                self.timings.append(time.monotonic_ns()-start)

    def exchange(self,raw,sequence,timeout):
        # Communicate through bounded OS pipes. A failed submission may stop
        # reading before a long historical input has been written.
        fd=self.container.process.stdin.fileno()
        os.set_blocking(fd,False)
        end=time.monotonic()+timeout
        with selectors.DefaultSelector() as writer:
            writer.register(fd,selectors.EVENT_WRITE)
            pending=memoryview(raw)
            while pending:
                remaining=end-time.monotonic()
                if remaining<=0 or not writer.select(remaining):
                    raise PolicyFailure("policy input deadline exceeded")
                try:
                    written=os.write(fd,pending[:65536])
                except BrokenPipeError as exc:
                    raise PolicyFailure("policy input closed") from exc
                pending=pending[written:]
        reply=self.read(end)
        while isinstance(reply,dict) and type(reply.get("sequence")) is int and reply["sequence"]<sequence:
            reply=self.read(end)
        if not isinstance(reply,dict) or reply.get("sequence")!=sequence:
            raise PolicyFailure("policy reply has no matching request")
        if not isinstance(reply,dict) or "value" not in reply:
            self.mem_failure |= isinstance(reply,dict) and reply.get("failed")=="MemoryError"
            raise PolicyFailure("release did not return a usable result")
        return reply["value"]

    def close(self):
        self.sel.close()
        self.container.process.stdin.close()
        with suppress(subprocess.TimeoutExpired):
            self.container.process.wait(timeout=1)
        self.container.__exit__(None,None,None)
        self.container.process.stdout.close()
        self.scratch.cleanup()

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()
