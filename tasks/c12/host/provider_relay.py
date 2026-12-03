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
UPSTREAM="cn.affordablerouter.com"
ROUTES=("/v1/responses","/v1/responses/compact")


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
        meta={"started_ns":time.time_ns(),"stage":self.server.stage(),"index":idx,"path":self.path,"request_sha256":hashlib.sha256(decoded).hexdigest()}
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
        try:
            remote.request("POST",self.path,body,{"Authorization":"Bearer "+self.server.secret,
                           "Content-Type":"application/json","Accept":"text/event-stream, application/json"})
            response=remote.getresponse()
            meta["status"]=response.status
            self.send_response(response.status)
            self.send_header("Content-Type",response.getheader("Content-Type","application/octet-stream"))
            self.send_header("Connection","close")
            self.end_headers()
            digest=hashlib.sha256()
            with gzip.open(folder/"response.raw.gz","xb",compresslevel=1) as log:
                while chunk:=response.read1(65536):
                    digest.update(chunk)
                    log.write(chunk)
                    self.wfile.write(chunk)
                    self.wfile.flush()
            meta["response_sha256"]=digest.hexdigest()
        except (OSError,client.HTTPException) as error:
            meta["transport_error"]=type(error).__name__
            if "status" not in meta:
                self.send_error(502,"Upstream transport unavailable")
        finally:
            self.close_connection=True
            remote.close()


class Relay(ThreadingMixIn,UnixStreamServer):
    daemon_threads=False
    def __init__(self,path,trace,*,secret=None,fixture=None,stage=lambda:"R1"):
        if bool(secret)==bool(fixture):
            raise ValueError("Select one private upstream or fixture")
        self.secret,self.fixture,self.stage=secret,fixture,stage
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

    @staticmethod
    def check(request,path):
        if type(request) is not dict or request.get("model")!=MODEL:
            raise ValueError("Unexpected model")
        if path==ROUTES[0] and request.get("reasoning",{}).get("effort")!="high":
            raise ValueError("Unexpected reasoning effort")
