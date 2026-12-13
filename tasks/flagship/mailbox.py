"""Process at most one public request at a time. Read and write untrusted paths only
inside the unprivileged participant container. No host file-system mount is required."""
import base64
import json
import re
import subprocess
import threading
import time

SCAN = """
import os,json
p='/run/desk'
print(json.dumps(sorted(n for n in os.listdir(p) if n.endswith('.req') and not os.path.exists(p+'/'+n[:-4]+'.response'))[:32]))
"""
READ = """
import os,stat,sys
fd=os.open('/run/desk/'+sys.argv[1], os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
with os.fdopen(fd,'rb') as f:
 if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError('bad request file type')
 data=f.read(65537)
 if len(data)>65536:raise ValueError('request exceeds limit')
 sys.stdout.buffer.write(data)
"""
WRITE = """
import os,sys
folder='/run/desk/'
name=sys.argv[1]
part=folder+name+'.host-part'
fd=os.open(part,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,'wb') as f:f.write(sys.stdin.buffer.read())
os.replace(part,folder+name+'.response')
"""


class Mailbox:
    def __init__(self,container,handler):
        self.container=container;self.handler=handler
        self.stop_event=threading.Event();self.error=None
        self.thread=threading.Thread(target=self._run,daemon=True)
        self.thread.start()

    def _exec(self,script,*args,data=None):
        return subprocess.run(["docker","exec","-i",self.container,"python3","-c",script,*args],
                              input=data,capture_output=True,check=True,timeout=15).stdout

    def _run(self):
        try:
            while not self.stop_event.is_set():
                names=json.loads(self._exec(SCAN))
                for name in names:
                    if not re.fullmatch("[0-9a-f]{32}\\.req",name):continue
                    ident=name[:-4]
                    try:
                        message=json.loads(self._exec(READ,name))
                        if message["id"]!=ident:raise ValueError("request ID mismatch")
                        data=self.handler(ident,message["action"],message["parameters"])
                        response=dict(id=ident,ok=True,data=data)
                    except (KeyError,ValueError) as exc:
                        response=dict(id=ident,ok=False,message=str(exc)[:300])
                    self._exec(WRITE,ident,data=json.dumps(response,allow_nan=False).encode())
                self.stop_event.wait(.2)
        except BaseException as exc:self.error=exc

    def close(self):
        self.stop_event.set();self.thread.join()
        if self.error:raise RuntimeError("workshop transport failed") from self.error
