from tasks.flagship.measurement import observer_docker
from concurrent.futures import Future
from pathlib import Path
import itertools
import json
import subprocess
import threading
from .transport import CandidateError


class Link:
    def __init__(self,fleet):
        self.writes=threading.Lock();self.seq=itertools.count();self.pending={}
        self.proc=subprocess.Popen([*observer_docker(),"run","--rm","-i","--name",fleet.prefix+"-observer","--network","none",
            "--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","160",
            "--user","65534:65534","--cpuset-cpus","2","-v",f"{Path(__file__).parent.resolve()}:/control:ro",
            "-v",f"{fleet.sockets}:/channel:ro","--entrypoint","python3",fleet.image,"-Bu","/control/forward.py"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.reader=threading.Thread(target=self.receive,daemon=True);self.reader.start()
    def receive(self):
        try:
            for line in self.proc.stdout:
                message=json.loads(line)
                with self.writes:future=self.pending.pop(message["seq"])
                if message["ok"]:future.set_result(message["value"])
                else:future.set_exception(CandidateError(message["error"]))
        finally:
            with self.writes:
                for f in self.pending.values():f.set_exception(RuntimeError("independent observer stopped"))
                self.pending.clear()
    def query(self,label,body):
        with self.writes:
            seq=next(self.seq);f=Future();self.pending[seq]=f
            self.proc.stdin.write(json.dumps({"seq":seq,"node":label,"body":body})+"\n");self.proc.stdin.flush()
        return f.result(timeout=25)
    def client(self,label):
        class Remote:
            def call(_,r):return self.query(label,r)
            independent=call
        return Remote()
    def __enter__(self):return self
    def __exit__(self,*exc):
        self.proc.stdin.close();self.reader.join(20)
        if self.reader.is_alive():self.proc.kill()
        ret=self.proc.wait(timeout=10)
        if ret and not exc[0]:raise RuntimeError("observer failed: "+self.proc.stderr.read()[-400:])
