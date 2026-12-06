"""Private native model gateway, with a Claude-to-ARK /api/v3 protocol adapter."""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
import gzip
import hashlib
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import re
import secrets
import socketserver
import threading
import time
from urllib.parse import urlsplit

from .desk import now,write_jsonl
from .sources import DATA, wire
from .protocol import TOOLS

LIMIT=32*1024*1024
ENDPOINTS={
    "codex":("https://cn.affordablerouter.com/v1","gpt-6.1-terra"),
    "claude":("https://ark.cn-beijing.volces.com/api/v3","deepseek-v4-1-flash-261017"),
}
PERMITTED_ROUTES={
    "codex":{"/v1/responses","/v1/responses/compact"},
    "claude":{"/v1/messages","/v1/messages/count_tokens"},
}
SECRET_PATTERN=re.compile(rb"(?<![a-z0-9])(?:sk-[a-zA-Z0-9-]{32,}|ark-[a-zA-Z0-9-]{28,})(?![a-z0-9])")
PRIVATE_PATTERN=re.compile(rb"w3-harbor-scorer-v[12]\.\d+|harbor-private-freeze")
PREFIXES=("mcp__harbor__","mcp__harbor_")
FORBIDDEN_TEXT_POLICY="A protected value crossed the gateway frame boundary"


class WireError(ValueError):
    pass


def public_name(name,namespace=""):
    if not isinstance(name,str) or not isinstance(namespace,str):
        return False
    if name in TOOLS and namespace in PREFIXES:
        return True
    return any(name.startswith(prefix) and name[len(prefix):] in TOOLS for prefix in PREFIXES)


def authoritative_tool(item, leaf, schema_field, schemas):
    # Native tool encoders may replace nested schemas with bare objects.
    # Preserve the six tool names and restore the same public contract for
    # both wires before the request leaves the trusted gateway.
    description,schema=schemas[leaf]
    return {**item,"description":description,schema_field:schema}


def public_tools(payload, schemas=TOOLS):
    allowed=[]
    entries=payload.get("tools")
    if entries is None:
        return allowed
    if not isinstance(entries,list):
        raise WireError("The tool definitions must be an array")
    for entry in entries:
        if not isinstance(entry,dict):
            continue
        name=entry.get("name")
        if entry.get("type")=="namespace" and name in PREFIXES:
            members=entry.get("tools",[])
            if not isinstance(members,list):
                raise WireError("The tool namespace must contain an array of definitions")
            tools=[authoritative_tool(t,t["name"],"parameters",schemas) for t in members
                   if isinstance(t,dict) and t.get("type")=="function"
                   and isinstance(t.get("name"),str) and t["name"] in TOOLS]
            if tools:
                allowed.append({**entry,"tools":tools})
        elif public_name(name) and entry.get("type","custom") in {"custom","function"}:
            prefix=next(p for p in PREFIXES if name.startswith(p) and name[len(p):] in TOOLS)
            field="input_schema" if "input_schema" in entry or "type" not in entry else "parameters"
            allowed.append(authoritative_tool(entry,name[len(prefix):],field,schemas))
    return allowed


def verify_calls(value):
    if isinstance(value,list):
        for item in value:
            verify_calls(item)
        return
    if not isinstance(value,dict):
        return
    if value.get("type") in ("function_call","custom_tool_call","tool_use","server_tool_use"):
        if not public_name(value.get("name",""),value.get("namespace","")):
            raise WireError("The provider requested an unavailable desk operation")
    for child in value.values():
        if isinstance(child,(dict,list)):
            verify_calls(child)


def content_text(fragment):
    if isinstance(fragment,str):
        return fragment
    if not isinstance(fragment,list):
        return ""
    return "\n".join(p.get("text","") for p in fragment if p.get("type")=="text")


def translate_ark(payload, schemas=TOOLS):
    messages=[]
    system=content_text(payload.get("system"))
    if system:
        messages.append({"role":"system","content":system})
    for item in payload.get("messages",()):
        role=item.get("role")
        content=item.get("content")
        if isinstance(content,str):
            messages.append({"role":role,"content":content})
            continue
        if role=="assistant":
            text=content_text(content)
            response={"role":"assistant","content":text or None}
            thinking="".join(v.get("thinking","") for v in content if v.get("type")=="thinking")
            if thinking:
                response["reasoning_content"]=thinking
            tools=[]
            for value in content:
                if value.get("type")=="tool_use":
                    if not public_name(value.get("name")):
                        raise WireError("Claude history requested a non-desk tool")
                    tools.append({"id":value["id"],"type":"function",
                                  "function":{"name":value["name"],"arguments":wire(value.get("input",{})).decode()}})
            if tools:
                response["tool_calls"]=tools
            if response["content"] or tools or thinking:
                messages.append(response)
            continue
        if role!="user":
            raise WireError("Unexpected message role in the Anthropic transport")
        text=[]
        for block in content or ():
            if block.get("type")=="text":
                text.append(block.get("text",""))
            elif block.get("type")=="tool_result":
                if text:
                    messages.append({"role":"user","content":"\n".join(text)})
                    text=[]
                messages.append({"role":"tool","tool_call_id":block["tool_use_id"],
                                 "content":content_text(block.get("content"))})
        if text:
            messages.append({"role":"user","content":"\n".join(text)})
    request={"model":payload["model"],"messages":messages,"max_completion_tokens":min(65536,max(1,int(payload.get("max_tokens",12288)))),
             "stream":True,"stream_options":{"include_usage":True}}
    if payload.get("stop_sequences"):
        request["stop"]=payload["stop_sequences"]
    tools=public_tools(payload, schemas)
    if tools:
        request["tools"]=[{"type":"function","function":{"name":t["name"],
                         "description":t.get("description",""),"parameters":t.get("input_schema",{})}} for t in tools]
        choice=payload.get("tool_choice",{}).get("type","auto")
        if choice=="tool":
            name=payload["tool_choice"].get("name","")
            if not public_name(name):
                raise WireError("Invalid Anthropic tool choice")
            request["tool_choice"]={"type":"function","function":{"name":name}}
        else:
            request["tool_choice"]={"any":"required","auto":"auto","none":"none"}.get(choice,"auto")
    thinking=payload.get("thinking",{})
    if thinking.get("type") in ("enabled","adaptive"):
        request["thinking"]={"type":"enabled"}
    elif thinking.get("type")=="disabled":
        request["thinking"]={"type":"disabled"}
    return request


@lru_cache(maxsize=1)
def tokenizer():
    import tiktoken
    archive=DATA/"o200k-base.tiktoken.gz"
    raw=gzip.decompress(archive.read_bytes())
    if hashlib.sha256(raw).hexdigest()!="446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d":
        raise WireError("The frozen context estimator vocabulary does not match")
    cache=Path(os.environ.get("W3_TOKENIZER_CACHE", "/tmp/w3-tokenizer-cache"))
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    key=hashlib.sha1(b"https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken").hexdigest()
    entry=cache/key
    if not entry.exists():
        temp=cache/(key+".tmp-"+secrets.token_hex(6))
        temp.write_bytes(raw)
        temp.replace(entry)
    os.environ["TIKTOKEN_CACHE_DIR"]=str(cache)
    return tiktoken.get_encoding("o200k_base")


def estimate(document):
    return len(tokenizer().encode_ordinary(wire(document).decode()))


def sse(name,data):
    return f"event: {name}\ndata: ".encode()+wire({"type":name,**data})+b"\n\n"


def ssedata(frame):
    fragment=b"\n".join(x[5:].lstrip() for x in frame.splitlines() if x.startswith(b"data:")).strip()
    return json.loads(fragment) if fragment and fragment!=b"[DONE]" else None


def frames(response):
    buffer=[]
    size=0
    while line:=response.readline(LIMIT+1):
        if len(line)+size>LIMIT:
            raise WireError("A model frame exceeded the transport limit")
        buffer.append(line)
        size+=len(line)
        if not line.rstrip(b"\r\n"):
            yield b"".join(buffer)
            buffer=[]
            size=0
    if buffer:
        yield b"".join(buffer)+b"\n\n"


class ArkReply:
    def __init__(self,model,input_estimate):
        self.id="msg_harbor_"+secrets.token_hex(12)
        self.model=model
        self.start_estimate=input_estimate
        self.block=-1
        self.active=None
        self.current_text=[]
        self.finished=[]
        self.pending=defaultdict(lambda:{"id":"","name":"","arguments":""})
        self.usage={}
        self.provider_model=None
        self.stop="end_turn"
        self.terminal=False

    def start(self):
        return sse("message_start",{"message":{"id":self.id,"type":"message","role":"assistant","model":self.model,
                   "content":[],"stop_reason":None,"stop_sequence":None,
                   "usage":{"input_tokens":self.start_estimate,"output_tokens":1}}})

    def close(self):
        if self.active is None:
            return
        text="".join(self.current_text)
        if self.active=="thinking":
            signature=hashlib.sha256(text.encode()).hexdigest()
            yield sse("content_block_delta",{"index":self.block,"delta":{"type":"signature_delta","signature":signature}})
            self.finished.append({"type":"thinking","thinking":text,"signature":signature})
        else:
            self.finished.append({"type":"text","text":text})
        yield sse("content_block_stop",{"index":self.block})
        self.active=None
        self.current_text=[]

    def text(self,kind,text):
        if self.active!=kind:
            yield from self.close()
            self.block+=1
            self.active=kind
            yield sse("content_block_start",{"index":self.block,"content_block":{"type":kind,kind:""}})
        self.current_text.append(text)
        yield sse("content_block_delta",{"index":self.block,"delta":{"type":kind+"_delta",kind:text}})

    def accept(self,item):
        if item.get("error"):
            raise WireError("ARK returned an error inside its stream")
        if item.get("model"):
            self.provider_model=item["model"]
        if item.get("usage"):
            self.usage=item["usage"]
        for choice in item.get("choices",()):
            delta=choice.get("delta") or {}
            if reasoning:=delta.get("reasoning_content"):
                yield from self.text("thinking",reasoning)
            if content:=delta.get("content"):
                yield from self.text("text",content)
            for entry in delta.get("tool_calls",()):
                target=self.pending[entry.get("index",0)]
                target["id"] += entry.get("id") or ""
                fn=entry.get("function") or {}
                target["name"]+=fn.get("name") or ""
                target["arguments"]+=fn.get("arguments") or ""
            if finish:=choice.get("finish_reason"):
                self.terminal=True
                self.stop={"tool_calls":"tool_use","length":"max_tokens","content_filter":"refusal"}.get(finish,"end_turn")

    def totals(self):
        cached=int((self.usage.get("prompt_tokens_details") or {}).get("cached_tokens",0))
        total=int(self.usage.get("prompt_tokens",self.start_estimate))
        output=int(self.usage.get("completion_tokens",estimate(self.finished)))
        return {"input_tokens":max(0,total-cached),"cache_read_input_tokens":cached,
                "cache_creation_input_tokens":0,"output_tokens":output}

    def finish(self):
        if not self.terminal:
            raise WireError("The provider closed its stream before an end-of-message receipt")
        yield from self.close()
        for ordinal,(_,tool) in enumerate(sorted(self.pending.items())):
            name=tool["name"]
            if not public_name(name):
                raise WireError("ARK returned a tool outside the desk capability boundary")
            self.block+=1
            identifier=tool["id"] or f"toolu_{self.id}_{ordinal}"
            raw=tool["arguments"] or "{}"
            try:
                arguments=json.loads(raw)
            except ValueError:
                # Deliver the raw invalid arguments to the native client's
                # standard tool-validation path without silently repairing them.
                arguments=None
            piece={"type":"tool_use","id":identifier,"name":name,"input":{}}
            self.finished.append({**piece,"input":arguments})
            yield sse("content_block_start",{"index":self.block,"content_block":piece})
            yield sse("content_block_delta",{"index":self.block,
                       "delta":{"type":"input_json_delta","partial_json":raw}})
            yield sse("content_block_stop",{"index":self.block})
        yield sse("message_delta",{"delta":{"stop_reason":self.stop,"stop_sequence":None},"usage":self.totals()})
        yield sse("message_stop",{})

    def whole(self):
        return wire({"id":self.id,"type":"message","role":"assistant","model":self.model,"content":self.finished,
                     "stop_reason":self.stop,"stop_sequence":None,"usage":self.totals()})


@dataclass
class StubReply:
    status:int
    mime:str
    body:bytes


class Gateway:
    def __init__(self,family,folder,clock,key="",stub=None,reasoning_effort=None, schemas=TOOLS):
        self.family=family
        self.schemas=schemas
        self.folder=folder
        self.clock=clock
        self.key=key
        self.stub=stub
        self.reasoning_effort=reasoning_effort
        self.endpoint,self.model=ENDPOINTS[family]
        self.local="harbor-local-"+secrets.token_hex(20)
        self.guard=threading.Lock()
        self.counter=0
        self.archives=folder/"wire"
        self.archives.mkdir(exist_ok=True)
        self.log_path=self.folder/"gateway.jsonl"
        self.provider=urlsplit(self.endpoint)

    def safe(self,blob):
        clues=[self.local.encode()]
        if self.key:
            clues.append(self.key.encode())
        if any(x in blob for x in clues) or SECRET_PATTERN.search(blob):
            raise WireError(FORBIDDEN_TEXT_POLICY)
        return blob

    def allocate(self):
        with self.guard:
            self.counter+=1
            return self.counter

    def log(self,value):
        with self.guard:
            write_jsonl(self.log_path,value)

    def accept(self,raw,route="/v1/responses"):
        self.safe(raw)
        if PRIVATE_PATTERN.search(raw):
            raise WireError("An evaluator-only marker reached a participant payload")
        doc=json.loads(raw)
        if not isinstance(doc,dict):
            raise WireError("Model body must be a JSON object")
        if doc.get("model") != self.model:
            raise WireError("The client named a model outside the frozen run configuration")
        if self.reasoning_effort and route=="/v1/responses":
            reasoning=doc.get("reasoning")
            if not isinstance(reasoning,dict) or reasoning.get("effort")!=self.reasoning_effort:
                raise WireError("The client request did not use the configured Codex reasoning effort")
        if "tools" in doc:
            doc["tools"]=public_tools(doc, self.schemas)
        verify_calls(doc.get("input",[]))
        return doc

    @contextmanager
    def remote(self,path,data):
        # Only the two fixed TLS endpoints can receive credentials. No
        # participant-selected header, method, host or redirect is forwarded.
        connection=HTTPSConnection(self.provider.hostname,timeout=240)
        header={"Authorization":"Bearer "+self.key,"Content-Type":"application/json",
                "Accept":"text/event-stream, application/json","User-Agent":"Harbor-W3-Benchmark/1"}
        try:
            connection.request("POST",path,data,header)
            yield connection.getresponse()
        finally:
            connection.close()


class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"

    def log_message(self,*_):
        pass

    def result(self,status,mime,data):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def reply_error(self,status,message):
        self.result(status,"application/json",wire({"type":"error","error":{"type":"api_error","message":message}}))

    def do_POST(self):
        gate=self.server.gateway
        number=gate.allocate()
        stem=f"{number:06}"
        begin=time.monotonic()
        uri=urlsplit(self.path)
        route=uri.path
        row={"id":number,"shift":gate.clock(),"time":now(),"route":route,
             "status":400,"upstream":False,"completed_response":False}
        headers=False
        try:
            token=self.headers.get("Authorization","").removeprefix("Bearer ") or self.headers.get("x-api-key","")
            if not secrets.compare_digest(token,gate.local):
                row["status"]=401
                raise WireError("Unauthorized local transport")
            if route not in PERMITTED_ROUTES[gate.family] or uri.netloc or uri.query not in ("","beta=true"):
                row["status"]=404
                raise WireError("The local route is unavailable")
            length=int(self.headers.get("Content-Length","-1"))
            if not 0<length<=LIMIT:
                raise WireError("Model request size is outside the transport limit")
            body=self.rfile.read(length)
            doc=gate.accept(body,route)
            self.archive(gate,stem+".client.json.gz",wire(doc))
            if gate.stub:
                ans=gate.stub(doc,route,row["shift"])
                gate.safe(ans.body)
                self.archive(gate,stem+".reply.gz",ans.body)
                row.update(status=ans.status,completed_response=ans.status==200)
                self.result(ans.status,ans.mime,ans.body)
                return
            if route.endswith("count_tokens"):
                count=estimate(translate_ark(doc, gate.schemas))
                row.update(status=200,completed_response=True,estimated_context=count)
                self.result(200,"application/json",wire({"input_tokens":count}))
                return
            provider_path=route if gate.family=="codex" else gate.provider.path+"/chat/completions"
            request_data=doc if gate.family=="codex" else translate_ark(doc, gate.schemas)
            outgoing=gate.safe(wire(request_data))
            if PRIVATE_PATTERN.search(outgoing):
                raise WireError("The outgoing provider request contained an evaluator-only marker")
            self.archive(gate,stem+".request.json.gz",outgoing)
            row.update(upstream=True,status=502,provider_url=f"https://{gate.provider.hostname}{provider_path}",
                       request_bytes=len(outgoing),request_sha256=hashlib.sha256(outgoing).hexdigest())
            with gate.remote(provider_path,outgoing) as resp:
                row["status"]=resp.status
                mime=resp.getheader("Content-Type","application/json")
                row["provider_content_type"]=mime
                if resp.status!=200:
                    error=resp.read(LIMIT+1)
                    try:
                        gate.safe(error)
                    except WireError:
                        error=b'{"error":{"message":"Protected provider error body withheld"}}'
                    self.archive(gate,stem+".provider.gz",error)
                    self.result(resp.status,mime,error)
                    return
                if gate.family=="claude":
                    adapted=ArkReply(gate.model,estimate(request_data))
                    client_wants_stream=bool(doc.get("stream"))
                    if client_wants_stream:
                        self.send_response(200)
                        self.send_header("Content-Type","text/event-stream")
                        self.end_headers()
                        headers=True
                        self.wfile.write(adapted.start())
                    with gzip.open(gate.archives/(stem+".provider.gz"),"wb",compresslevel=3) as original, \
                         gzip.open(gate.archives/(stem+".reply.gz"),"wb",compresslevel=3) as translated:
                        for frame in frames(resp):
                            original.write(gate.safe(frame))
                            event=ssedata(frame)
                            if event is not None:
                                for part in adapted.accept(event):
                                    self.deliver(part,translated,client_wants_stream)
                        for part in adapted.finish():
                            self.deliver(part,translated,client_wants_stream)
                    row.update(completed_response=True,usage=adapted.usage,provider_model=adapted.provider_model)
                    if not client_wants_stream:
                        self.result(200,"application/json",adapted.whole())
                elif mime.startswith("text/event-stream"):
                    self.send_response(200)
                    self.send_header("Content-Type",mime)
                    self.end_headers()
                    headers=True
                    with gzip.open(gate.archives/(stem+".reply.gz"),"wb",compresslevel=3) as file:
                        for frame in frames(resp):
                            item=ssedata(gate.safe(frame))
                            if item is not None:
                                verify_calls(item)
                                if item.get("type") in ("response.completed","response.incomplete","response.failed"):
                                    meta=item.get("response",{})
                                    row.update(completed_response=item["type"]=="response.completed",usage=meta.get("usage",{}),
                                               provider_model=meta.get("model"),terminal_type=item["type"])
                            self.deliver(frame,file,True)
                else:
                    data=gate.safe(resp.read(LIMIT+1))
                    item=json.loads(data)
                    verify_calls(item)
                    self.archive(gate,stem+".reply.gz",data)
                    row.update(completed_response=True,usage=item.get("usage") or {},provider_model=item.get("model"))
                    self.result(200,mime,data)
        except (OSError,ValueError,KeyError,TypeError,RecursionError) as problem:
            row["error"]=type(problem).__name__+": "+str(problem)[:500] if isinstance(problem,WireError) else type(problem).__name__
            if not headers:
                try:
                    self.reply_error(row["status"] if row["status"]>=400 else 502,row["error"])
                except OSError:
                    pass
        finally:
            gate.log({**row,"duration_s":round(time.monotonic()-begin,4)})

    def do_GET(self):
        self.reply_error(405,"Only model completion POST requests are permitted")

    def deliver(self,part,log,forward):
        log.write(part)
        if forward:
            self.wfile.write(part)
            self.wfile.flush()

    @staticmethod
    def archive(gate,filename,content):
        with gzip.open(gate.archives/filename,"wb",compresslevel=3) as logfile:
            logfile.write(content)


@contextmanager
def serve(socket_path,gateway):
    with socketserver.ThreadingUnixStreamServer(str(socket_path),Handler) as server:
        server.daemon_threads=True
        server.gateway=gateway
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()
