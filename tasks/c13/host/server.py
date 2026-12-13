"""Restricted Unix socket for one participant session. All private state lives outside the mount."""
import argparse
import json
import os
from pathlib import Path
import socket
import socketserver
import struct
import threading

from tasks.c13.public.intake_contract import MAX_TOTAL
from .build import stage_check
from .desk import Desk
from .oci import ROLE_UID
from .sidecar import run as preview


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    request_queue_size=12

    def __init__(self,shared,desk,agent_uid=ROLE_UID["agent"]):
        self.agent_uid=agent_uid
        self.desk=desk
        self.slots=threading.BoundedSemaphore(3)
        self.journal=Path(desk.db).parent/"requests.jsonl"
        super().__init__(str(Path(shared)/"intake.sock"),Handler)
        os.chown(self.server_address,self.agent_uid,-1)
        os.chmod(self.server_address,0o600)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(120)
        try:
            pid,uid,_=struct.unpack("3i",self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid!=self.server.agent_uid:
                raise ValueError("Wrong desk role")
            with self.server.slots:
                (length,)=struct.unpack("!I",self.rfile.read(4))
                if length>MAX_TOTAL*1.5+65536:
                    raise ValueError("Request too large")
                data=self.rfile.read(length)
                if len(data)!=length:
                    raise ValueError("Truncated request")
                request=json.loads(data)
                if request.get("action")=="self-memory":
                    status=Path(f"/proc/{pid}/status").read_text()
                    result={line.partition(":")[0]:int(line.split()[1])*1024 for line in status.splitlines()
                            if line.startswith(("VmHWM:","VmRSS:"))}
                else:
                    result=self.server.desk.handle(request)
        except (KeyError,ValueError,TypeError,UnicodeError,struct.error,RecursionError):
            result={"ok":False,"error":"Invalid or unavailable desk operation"}
        except Exception:
            # Infrastructure errors go to the private harness, never to participant output.
            import traceback
            traceback.print_exc()
            result={"ok":False,"error":"Desk service unavailable"}
        if "request" in locals() and isinstance(request,dict):
            entry={"action":request.get("action"),"request_id":request.get("request_id"),
                   "stage":request.get("stage"),"response":result}
            with self.server.journal.open("a") as log:
                log.write(json.dumps(entry,separators=(",",":"))+"\n")
        self.wfile.write(json.dumps(result,separators=(",",":")).encode()+b"\n")


def serve(runtime,images,private,workspace,shared):
    material=json.loads((workspace/"scope_manifest.json").read_bytes())["material"]
    desk=Desk(private,workspace,shared,lambda t,q:preview(runtime,images/"sidecar",t,q),
              lambda stage,files:stage_check(runtime,images/"toolchain",images/"hybrid",stage,files,
                                             material=material,frozen=shared/"frozen_v1"),material=material)
    path=shared/"intake.sock"
    if path.exists():
        raise FileExistsError(path)
    with Server(shared,desk) as server:
        try:
            server.serve_forever()
        finally:
            path.unlink(missing_ok=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime",type=Path)
    p.add_argument("images",type=Path)
    p.add_argument("private",type=Path)
    p.add_argument("workspace",type=Path)
    p.add_argument("shared",type=Path)
    a=p.parse_args()
    serve(a.runtime,a.images,a.private,a.workspace,a.shared)
