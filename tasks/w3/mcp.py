"""Trusted JSON-RPC endpoint for native clients; stdio lives in the sandbox."""

from contextlib import contextmanager
import json
import math
import socketserver
import threading

from .sources import wire
from .protocol import TOOLS

FRAME_LIMIT=130_000
VERSIONS=("2024-11-05","2025-03-26","2025-06-18","2025-11-25")


def pairs(entries):
    out={}
    for key,value in entries:
        if key in out and value!=out[key]:
            raise ValueError("Duplicate JSON key with conflicting values")
        out[key]=value
    return out


def invalid_json_constant(value):
    raise ValueError(f"{value} is not valid JSON")


def finite_json_float(value):
    number=float(value)
    if not math.isfinite(number):
        raise ValueError("JSON number is outside the finite range")
    return number


class Protocol:
    def __init__(self,desk,schemas=TOOLS):
        self.desk=desk
        self.schemas=schemas

    def deliver(self,message):
        if not isinstance(message,dict) or message.get("jsonrpc")!="2.0":
            return self.failure(None,-32600,"Expected a JSON-RPC 2.0 object")
        identity=message.get("id")
        method=message.get("method","")
        args=message.get("params",{})
        if identity is None:
            return None
        if not isinstance(args,dict):
            return self.failure(identity,-32602,"Parameters must be an object")
        if method=="initialize":
            version=args.get("protocolVersion")
            if version not in VERSIONS:
                version=VERSIONS[1]
            result={"protocolVersion":version,"capabilities":{"tools":{}},
                    "serverInfo":{"name":"harbor","version":"1.0.0"}}
        elif method=="ping":
            result={}
        elif method=="tools/list":
            result={"tools":[{"name":name,"description":description,"inputSchema":schema}
                             for name,(description,schema) in self.schemas.items()]}
        elif method=="tools/call":
            name=args.get("name")
            if not isinstance(name,str) or name not in self.schemas:
                return self.failure(identity,-32602,"Unknown Harbor tool")
            data=self.desk.call(name,args.get("arguments",{}))
            result={"content":[{"type":"text","text":wire(data).decode()}],"isError":not data["ok"]}
        elif method in ("resources/list","prompts/list","resources/templates/list"):
            result={method.split("/")[0] if method!="resources/templates/list" else "resourceTemplates":[]}
        else:
            return self.failure(identity,-32601,"Unknown MCP method")
        return {"jsonrpc":"2.0","id":identity,"result":result}

    @staticmethod
    def failure(identity,code,message):
        return {"jsonrpc":"2.0","id":identity,"error":{"code":code,"message":message}}


class SocketHandler(socketserver.StreamRequestHandler):
    def handle(self):
        while frame:=self.rfile.readline(FRAME_LIMIT+1):
            if len(frame)>FRAME_LIMIT:
                self.send(self.server.protocol.failure(None,-32600,"Message exceeds the tool transport limit"))
                break
            try:
                value=json.loads(frame,object_pairs_hook=pairs,parse_constant=invalid_json_constant,
                                 parse_float=finite_json_float)
            except (ValueError,UnicodeError,RecursionError):
                self.send(self.server.protocol.failure(None,-32700,"Malformed JSON-RPC message"))
                continue
            result=self.server.protocol.deliver(value)
            if result is not None:
                self.send(result)

    def send(self,result):
        self.wfile.write(wire(result)+b"\n")
        self.wfile.flush()


@contextmanager
def serve(path,desk,schemas=TOOLS):
    with socketserver.ThreadingUnixStreamServer(str(path),SocketHandler) as server:
        server.daemon_threads=True
        server.protocol=Protocol(desk, schemas)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()
