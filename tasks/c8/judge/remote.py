"""Host interface to a measured policy worker with per-episode resource accounting."""

import json
from pathlib import Path
import subprocess
import sys

from .seat import PolicyFailure


class RemoteSeat:
    def __init__(self,runtime,images,state,files,history):
        self.config={"runtime":str(runtime),"image":str(images/"participant"),"state":str(state),
                     "files":files,"history":str(history)}
        self.measure={"ns":[],"memory":None}
        self.process=None
        self.ready=False

    def exchange(self,operation):
        self.process.stdin.write(json.dumps(operation,separators=(",",":"),allow_nan=True)+"\n")
        self.process.stdin.flush()
        line=self.process.stdout.readline()
        if not line:
            raise RuntimeError("resource witness stopped before issuing evidence")
        return json.loads(line)

    def __enter__(self):
        self.process=subprocess.Popen([sys.executable,"-B","-m","tasks.c8.judge.witness"],
            cwd=Path(__file__).resolve().parents[3],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            text=True,encoding="utf-8")
        try:
            self.ready=self.exchange(self.config).get("ready",False)
        except BaseException:
            self.close()
            raise
        return self

    def call(self,message,timeout=5.):
        if not self.ready:
            raise PolicyFailure("frozen package failed to initialize")
        response=self.exchange({"call":message,"timeout":timeout})
        if "value" not in response:
            raise PolicyFailure(response.get("failed","invalid measured response"))
        return response["value"]

    def close(self):
        try:
            if self.ready:
                self.measure=self.exchange({"close":True})
        finally:
            self.ready=False
            if self.process:
                self.process.stdin.close()
                self.process.stdout.close()
                try:
                    self.process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()

    def __exit__(self,*_):
        self.close()
