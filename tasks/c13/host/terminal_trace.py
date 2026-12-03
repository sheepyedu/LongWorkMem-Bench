"""Host-owned byte journal of the native Codex terminal transport."""
import gzip
import hashlib
import json
from pathlib import Path
import socket
from socketserver import BaseRequestHandler,ThreadingMixIn,UnixStreamServer
import struct
from threading import Lock,Thread
from time import time_ns


class Handler(BaseRequestHandler):
    def handle(self):
        with self.server.lock:
            self.server.number+=1
            folder=self.server.trace/f"{self.server.number:05d}"
            folder.mkdir(mode=0o700)
        with socket.socket(socket.AF_UNIX) as remote:
            remote.connect(str(self.server.terminal))
            def copy(source,target,name):
                times=folder/(name+".offsets.jsonl")
                with gzip.open(folder/(name+".raw.gz"),"xb",compresslevel=1) as stream, times.open("x") as clock:
                    count=0
                    try:
                        while chunk:=source.recv(65536):
                            count+=len(chunk)
                            clock.write(json.dumps([count,time_ns()])+"\n")
                            stream.write(chunk)
                            target.sendall(chunk)
                    except (BrokenPipeError,ConnectionResetError):
                        pass
                    finally:
                        try:target.shutdown(socket.SHUT_WR)
                        except OSError:pass
            incoming=Thread(target=copy,args=(self.request,remote,"commands"))
            incoming.start()
            copy(remote,self.request,"results")
            incoming.join()


class Journal(ThreadingMixIn,UnixStreamServer):
    daemon_threads=False
    def __init__(self,path,terminal,trace):
        self.trace=Path(trace)
        self.trace.mkdir(mode=0o700)
        self.terminal=terminal
        self.lock=Lock()
        self.number=0
        super().__init__(str(path),Handler)
        path.chmod(0o666)


def take(stream,n):
    data=stream.read(n)
    if len(data)!=n:raise ValueError("Truncated terminal frame")
    return data


def messages(path,*,offsets=False):
    with gzip.open(path,"rb") as stream:
        headers=[]
        while True:
            line=stream.readline(8192)
            if not line:
                if not headers:return
                raise ValueError("Incomplete terminal handshake")
            if line==b"\r\n":break
            headers.append(line)
            if sum(map(len,headers))>32768:raise ValueError("Oversized handshake")
        if not any(b"upgrade: websocket" in h.lower() for h in headers):
            raise ValueError("Unexpected terminal transport")
        packet=bytearray()
        while octet:=stream.read(1):
            head=octet[0];b=take(stream,1)[0];length=b&127
            if length==126:length=struct.unpack(">H",take(stream,2))[0]
            elif length==127:length=struct.unpack(">Q",take(stream,8))[0]
            if length>256<<20:raise ValueError("Oversized terminal message")
            mask=take(stream,4) if b&128 else None
            data=take(stream,length)
            if head&15 in (8,9,10):continue
            if head&0x70:raise ValueError("Unsupported WebSocket extension")
            if mask:data=bytes(x^mask[i%4] for i,x in enumerate(data))
            packet.extend(data)
            if head&128:
                value=json.loads(packet)
                yield (stream.tell(),value) if offsets else value
                packet.clear()
        if packet:raise ValueError("Incomplete terminal packet")


def index(root):
    result=[]
    for channel in sorted(root.iterdir()):
        row={}
        for direction in ("commands","results"):
            path=channel/(direction+".raw.gz")
            events=[]
            for i,v in enumerate(messages(path),1):
                # Outputs and source patches remain in the original protected
                # stream. Keep one locator per command, response or notification.
                events.append({"index":i,"method":v.get("method"),"id":v.get("id"),"fields":sorted(v)})
            with path.open("rb") as f:
                row[direction]={"sha256":hashlib.file_digest(f,"sha256").hexdigest(),"messages":events}
        result.append(row)
    return result
