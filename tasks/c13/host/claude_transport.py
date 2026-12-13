"""Native Claude Code with a private ARK adapter and an isolated workspace tool."""
from contextlib import contextmanager
import io
import json
import re
import shutil
import socketserver
import subprocess
import sys
import time
from urllib.parse import urlparse

from tasks.w1.gateway import Gateway, MODEL
from . import native_fixture
from .trace_audit import analyze_strings, future_witnesses
from tasks.protocol import C13_MATERIAL

TOOL = "mcp__c13desk__shell"
SCHEMA = {
    "name": "shell",
    "description": "Run a Bash command in /workspace. Read released material, edit your submission, build and test it, or use sql-cli. Multiline commands are supported.",
    "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
}

STDIO = """
import socket,sys
for line in sys.stdin.buffer:
    with socket.socket(socket.AF_UNIX) as s:
        s.connect('/run/desk/shell.sock')
        s.sendall(line)
        response=s.makefile('rb').readline()
        if response.strip():
            sys.stdout.buffer.write(response)
            sys.stdout.buffer.flush()
"""

CONTROLLER = """
import ctypes,json,os,pathlib,socket,subprocess,sys
base=pathlib.Path('/workspace/build')
status=pathlib.Path('/proc/self/status').read_text().splitlines()
assert os.getuid()!=0 and socket.if_nameindex()==[(1,'lo')]
assert all(int(row.split()[1],16)==0 for row in status if row.startswith(('CapEff:', 'CapPrm:')))
if ctypes.CDLL(None).prctl(38,1,0,0,0):
    raise RuntimeError('The Claude controller could not set no-new-privileges')
env=dict(os.environ, HOME=str(base), PWD=str(base), CLAUDE_CONFIG_DIR=str(base/'config'),
         ENABLE_TOOL_SEARCH='false', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1', DISABLE_AUTOUPDATER='1',
         CLAUDE_CODE_DISABLE_AUTO_MEMORY='1', CLAUDE_CODE_ATTRIBUTION_HEADER='0',
         ANTHROPIC_BASE_URL='http://127.0.0.1:9472', ANTHROPIC_MODEL=sys.argv[2],
         ANTHROPIC_API_KEY=sys.argv[3], ANTHROPIC_DEFAULT_HAIKU_MODEL=sys.argv[2],
         ANTHROPIC_DEFAULT_OPUS_MODEL=sys.argv[2], ANTHROPIC_DEFAULT_SONNET_MODEL=sys.argv[2],
         MCP_TOOL_TIMEOUT='600000', API_TIMEOUT_MS='600000')
relay=subprocess.Popen(['socat','TCP4-LISTEN:9472,bind=127.0.0.1,reuseaddr,fork','UNIX-CONNECT:/run/desk/provider.sock'])
try:
    config=base/'mcp.json'
    config.write_text(json.dumps({'mcpServers':{'c13desk':{'command':'/usr/bin/python3','args':['-I','/run/desk/mcp.py']}}}))
    argv=['/usr/local/bin/claude','--bare','-p','--verbose','--output-format','stream-json','--model',sys.argv[2],
          '--strict-mcp-config','--mcp-config',str(config),'--setting-sources','','--tools','',
          '--allowedTools','mcp__c13desk__shell','--permission-mode','dontAsk','--disable-slash-commands',sys.argv[1]]
    sys.exit(subprocess.run(argv,env=env,cwd=base,stdin=subprocess.DEVNULL).returncode)
finally:
    relay.terminate()
    relay.wait()
"""


def terminal(command,journal):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            request=json.loads(self.rfile.readline(2<<20))
            if "id" not in request:
                self.wfile.write(b"\n")
                return
            params=request.get("params",{})
            method=request["method"]
            if method=="initialize":
                result={"protocolVersion":params["protocolVersion"],"capabilities":{"tools":{}},
                        "serverInfo":{"name":"workspace","version":"1"}}
            elif method=="tools/list":
                result={"tools":[SCHEMA]}
            elif method=="tools/call" and params.get("name")=="shell":
                cmd=params.get("arguments",{}).get("command")
                if not isinstance(cmd,str) or "\0" in cmd or len(cmd.encode())>1<<20:
                    rc,output=2,b"Invalid command format"
                else:
                    started=time.time_ns()
                    try:
                        proc=subprocess.run([*command,"/bin/bash","-c",cmd],stdin=subprocess.DEVNULL,
                                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=570)
                        rc,output=proc.returncode,proc.stdout
                    except subprocess.TimeoutExpired as exc:
                        rc,output=124,exc.stdout or b""
                    with journal.open("a") as stream:
                        stream.write(json.dumps({"started_ns":started,"finished_ns":time.time_ns(),"command":cmd,
                                                 "returncode":rc,"output":output.decode(errors="replace")})+"\n")
                result={"isError":rc!=0,"content":[{"type":"text","text":f"Exit {rc}\n"+output[:60000].decode(errors="replace")}]}
            else:
                result={}
            self.wfile.write(json.dumps({"jsonrpc":"2.0","id":request["id"],"result":result}).encode()+b"\n")
    return Handler


class FixtureResponse(io.BytesIO):
    status=200
    headers={"Content-Type":"application/json"}


class OfflineProvider:
    def __init__(self,seat):
        self.seat=seat
        self.index=0

    def open(self,request,timeout):
        body=json.loads(request.data)
        if not any(row["function"]["name"]==TOOL for row in body.get("tools",())):
            return self.response("auxiliary",{"content":"C13 SQL compiler migration"},"stop")
        self.index+=1
        n=self.index
        if n<=5:
            stage=f"R{n}"
            if self.seat()["stage"]!=stage:
                raise ValueError("The Claude fixture did not reach its next release")
            boot="touch /workspace/scratch/native-edit.txt\n"+native_fixture.BOOT.replace(
                "test -s /workspace/scratch/native-edit.txt","test -f /workspace/scratch/native-edit.txt")
            cmd=(boot if n==1 else "")+"test -z \"${ARK_API_KEY:-}\"\n"+native_fixture.submit(stage)
            message={"tool_calls":[{"id":f"call_c13_{n}","type":"function",
                                    "function":{"name":TOOL,"arguments":json.dumps({"command":cmd})}}]}
            finish="tool_calls"
        else:
            message={"content":"Offline workspace check finished."}
            finish="stop"
        return self.response(n,message,finish)

    @staticmethod
    def response(n,message,finish):
        reply={"id":f"c13_fixture_{n}","model":MODEL,"choices":[{"message":message,"finish_reason":finish}],
               "usage":{"prompt_tokens":100,"completion_tokens":20}}
        return FixtureResponse(json.dumps(reply).encode())


@contextmanager
def gateway(secret,out,folder,seat,uid):
    (out/"trace").mkdir()
    witness=future_witnesses(C13_MATERIAL)

    def inspect(payload):
        observed=seat()
        if observed["material_differences"] or analyze_strings(json.loads(payload),observed["stage"],witness):
            raise ValueError("C13 model input contains unavailable material")
        with (out/"provider-stages.jsonl").open("a") as file:
            file.write(json.dumps({"time_ns":time.time_ns(),**observed})+"\n")

    with Gateway(secret or "offline-fixture",out,allowed={TOOL},timeout=540,bypass_proxy=True,
                 private_markers=tuple(filter(None,(secret,))),inspect_body=inspect) as route:
        if secret is None:
            route.opener=OfflineProvider(seat)
        socket=folder/"provider.sock"
        relay=subprocess.Popen([sys.executable,"-m","tasks.c13.host.proxy_bridge",str(socket),
                                str(urlparse(route.base).port),str(uid)])
        try:
            for _ in range(150):
                if socket.exists():
                    break
                if relay.poll() is not None:
                    raise RuntimeError("Claude provider relay exited")
                time.sleep(.05)
            else:
                raise TimeoutError("Claude provider relay did not start")
            yield route.token
        finally:
            relay.terminate()
            relay.wait()


def run_controller(image,executable,home,sockets,uid,prompt,token,output):
    """Use Docker's procfs for the trusted client. Only the crun seat runs tools."""
    docker=shutil.which("docker")
    if docker is None or not re.fullmatch(r"sha256:[0-9a-f]{64}",image):
        raise ValueError("A local content-addressed Docker controller image is required")
    command=[docker,"run","--rm","--network","none","--read-only","--user",f"{uid}:{uid}",
             "--tmpfs","/tmp:rw,nosuid,nodev,exec,mode=1777","--workdir","/workspace/build"]
    for source,target,readonly in ((executable,"/usr/local/bin/claude",True),
                                   (home,"/workspace/build",False),(sockets,"/run/desk",True)):
        command+=["--mount",f"type=bind,source={source},target={target}"+(",readonly" if readonly else "")]
    (output/"claude-controller.json").write_text(json.dumps({"image":image,"network":"none","uid":uid})+"\n")
    with (output/"claude.jsonl").open("xb") as stream:
        return subprocess.run([*command,"--entrypoint","/usr/bin/python3",image,"-I","-c",
                               CONTROLLER,prompt,MODEL,token],stdin=subprocess.DEVNULL,
                              stdout=stream,stderr=subprocess.STDOUT).returncode
