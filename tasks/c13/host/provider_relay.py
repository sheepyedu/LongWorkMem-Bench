"""Host-only Responses relay. Persist request and response bodies without bearer headers."""
import gzip
import hashlib
from http import client
from http.server import BaseHTTPRequestHandler
import json
import os
import time
from pathlib import Path
from socketserver import ThreadingMixIn, UnixStreamServer
from threading import Lock

MODEL="gpt-6.1-terra"
REASONING_EFFORTS=("high","xhigh")
UPSTREAM="cn.affordablerouter.com"
ROUTES=("/v1/responses","/v1/responses/compact")


def checked_chunks(stream,secret):
    key=secret.encode()
    pending=b""
    while chunk:=stream.read1(65536):
        data=pending+chunk
        if key in data:
            raise ValueError("Credential detected in upstream response")
        # Hold only a suffix that could begin the credential. Completed SSE
        # frames must reach the native client even when upstream stays open.
        boundary=max(0,len(data)-len(key)+1)
        first_held=next((index for index in range(boundary,len(data))
                         if key.startswith(data[index:])),len(data))
        if first_held:
            yield data[:first_held]
        pending=data[first_held:]
    if pending:
        yield pending


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            length=int(self.headers.get("Content-Length","0"))
            if self.path not in ROUTES or not 0<length<=256<<20:
                self.send_error(403)
                return
            body=self.rfile.read(length)
            if len(body)!=length:
                raise ValueError("incomplete request")
            encoding=self.headers.get("Content-Encoding","identity")
            if encoding=="identity":
                decoded=body
            elif encoding=="gzip":
                decoded=gzip.decompress(body)
            elif encoding=="zstd":
                import zstandard
                decoded=zstandard.ZstdDecompressor().decompress(body,max_output_size=256<<20)
            else:
                raise ValueError("unsupported request compression")
            request=json.loads(decoded)
            self.server.check(request,self.path)
        except (ValueError,TypeError,OSError,ImportError):
            self.send_error(400,"Invalid native request")
            return
        idx=self.server.next_index()
        folder=self.server.trace/f"{idx:06d}"
        folder.mkdir(mode=0o700)
        # Native sends no upstream credential. Reject any unexpected inclusion
        # before persistence and never log HTTP headers.
        if self.server.secret and self.server.secret.encode() in decoded:
            self.send_error(403)
            return
        (folder/"request.json.gz").write_bytes(gzip.compress(decoded,mtime=0))
        witnessed=self.server.stage()
        meta={"started_ns":time.time_ns(),**witnessed,"index":idx,"path":self.path,"request_sha256":hashlib.sha256(decoded).hexdigest()}
        try:
            if self.server.fixture:
                self.server.fixture(self,folder,request,meta)
            else:
                self.forward(folder,decoded,meta)
        finally:
            meta["finished_ns"]=time.time_ns()
            (folder/"exchange.json").write_text(json.dumps(meta)+"\n")

    def forward(self,folder,body,meta):
        remote=client.HTTPSConnection(UPSTREAM,timeout=600)
        digest=hashlib.sha256()
        log_path=folder/"response.raw.gz"
        try:
            remote.request("POST",self.path,body,{"Authorization":"Bearer "+self.server.secret,
                           "Content-Type":"application/json","Accept":"text/event-stream, application/json"})
            response=remote.getresponse()
            meta["status"]=response.status
            self.send_response(response.status)
            self.send_header("Content-Type",response.getheader("Content-Type","application/octet-stream"))
            self.send_header("Connection","close")
            self.end_headers()
            connected=True
            with gzip.open(log_path,"xb",compresslevel=1) as log:
                for chunk in checked_chunks(response,self.server.secret):
                    digest.update(chunk)
                    log.write(chunk)
                    if connected:
                        try:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except (BrokenPipeError,ConnectionResetError):
                            connected=False
                            meta["client_disconnected"]=True
        except (OSError,ValueError,client.HTTPException) as error:
            meta["transport_error"]=type(error).__name__
            if "status" not in meta:
                meta["status"]=502
                self.send_error(502,"Upstream transport unavailable")
        finally:
            if not log_path.exists():
                log_path.write_bytes(gzip.compress(b"",mtime=0))
            meta["response_sha256"]=digest.hexdigest()
            self.close_connection=True
            remote.close()


class Relay(ThreadingMixIn,UnixStreamServer):
    daemon_threads=False
    def __init__(self,path,trace,*,secret=None,fixture=None,stage=lambda:"R1",effort="high"):
        if bool(secret)==bool(fixture):
            raise ValueError("Select one private upstream or fixture")
        if effort not in REASONING_EFFORTS:
            raise ValueError("Unexpected configured reasoning effort")
        self.secret,self.fixture,self.stage=secret,fixture,stage
        self.effort=effort
        self.trace=Path(trace)
        self.trace.mkdir(parents=True,mode=0o700,exist_ok=False)
        self.lock=Lock()
        self.count=0
        super().__init__(os.fspath(path),Handler)
        Path(path).chmod(0o666)

    def next_index(self):
        with self.lock:
            self.count+=1
            return self.count

    def check(self,request,path):
        if type(request) is not dict or request.get("model")!=MODEL:
            raise ValueError("Unexpected model")
        if path==ROUTES[0]:
            reasoning=request.get("reasoning")
            if not isinstance(reasoning,dict) or reasoning.get("effort")!=self.effort:
                raise ValueError("Unexpected reasoning effort")
