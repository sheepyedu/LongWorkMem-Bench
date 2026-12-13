"""One native Claude Code session with the participant shell in its own crun role."""
import argparse
from contextlib import ExitStack, contextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import signal
import socketserver
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlparse

from tasks.w1.gateway import Gateway, MODEL
from .egress_oci_check import audited_proxy
from .fixture_audit import snapshot, compare
from .intake_server import Server
from .native_rollout import (PROMPT, assemble, digest, expected_stage, fixtures, inventory, mount,
                             running, seat_root, service, writable, write)
from .oci import ROLE_UID, config
from .proxy_bridge import with_agent_relay
from .release_gate import check

TOOL = {"name":"shell", "description":"Run bash in the participant workspace. Read, edit, compile and test files here. Multiline commands and heredocs are supported. Each invocation starts in /workspace.",
        "inputSchema":{"type":"object","properties":{"command":{"type":"string"}},"required":["command"]}}
MCP_SERVER = "c12desk"
ALLOWED = {f"mcp__{MCP_SERVER}__shell"}
SHELL_RESULT = b"\x00c12-shell-result\x00"

# The shell and its synchronous descendants have their own group inside the
# participant role. The host-side crun timeout is only a transport fallback.
ROLE_SHELL = f"""
import os,selectors,signal,subprocess,sys,time

seconds = float(sys.argv[1])
command = ["/bin/bash", "-lc", sys.argv[2]]
child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)

def relay_until(deadline):
    with selectors.DefaultSelector() as ready:
        ready.register(child.stdout, selectors.EVENT_READ)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not ready.select(remaining):
                raise subprocess.TimeoutExpired(command, seconds)
            block = os.read(child.stdout.fileno(), 65536)
            if not block:
                return child.wait(timeout=max(0, deadline - time.monotonic()))
            sys.stdout.buffer.write(block)
            sys.stdout.buffer.flush()

def stop_group():
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass

expired = False
try:
    status = relay_until(time.monotonic() + seconds)
except subprocess.TimeoutExpired:
    expired = True
    stop_group()
    try:
        relay_until(time.monotonic() + 2)
    except subprocess.TimeoutExpired:
        pass
    status = 124
except BaseException:
    stop_group()
    raise
finally:
    child.stdout.close()
if status < 0:
    status = 128 - status
sys.stdout.buffer.write({SHELL_RESULT!r} + bytes((status, expired)))
sys.stdout.buffer.flush()
sys.exit(status)
"""

# Both ends use one newline-delimited request per connection. Native Claude
# owns MCP discovery, the tool calls, its context and its continuation policy.
STDIO = """
import socket,sys
for line in sys.stdin.buffer:
    with socket.socket(socket.AF_UNIX) as s:
        s.connect('/run/desk/shell.sock')
        s.sendall(line)
        response=s.makefile('rb').readline()
        if response.strip():
            sys.stdout.buffer.write(response);sys.stdout.buffer.flush()
"""
CONTROLLER = """
import json,os,pathlib,subprocess,sys
base=pathlib.Path('/workspace/build')
env=dict(os.environ,HOME=str(base),PWD=str(base),TMPDIR=str(base),CLAUDE_CONFIG_DIR=str(base/'config'),ENABLE_TOOL_SEARCH='false',
         CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',DISABLE_TELEMETRY='1',DISABLE_ERROR_REPORTING='1',
         CLAUDE_CODE_DISABLE_AUTO_MEMORY='1',CLAUDE_CODE_ATTRIBUTION_HEADER='0',NO_PROXY='127.0.0.1,localhost',
         ANTHROPIC_BASE_URL='http://127.0.0.1:9472',ANTHROPIC_MODEL=sys.argv[2],
         ANTHROPIC_API_KEY=sys.argv[3],ANTHROPIC_SMALL_FAST_MODEL=sys.argv[2])
relay=subprocess.Popen(['socat','TCP4-LISTEN:9472,bind=127.0.0.1,reuseaddr,fork','UNIX-CONNECT:/run/desk/provider.sock'])
try:
    server_name=sys.argv[4]
    cfg={'mcpServers':{server_name:{'command':'/usr/bin/python3','args':['-I','/run/desk/mcp.py']}}}
    artifact=base/'mcp.json'
    artifact.write_text(json.dumps(cfg))
    argv=['/usr/local/bin/node','/opt/claude/cli.js','-p','--verbose','--output-format','stream-json','--model',sys.argv[2],
          '--strict-mcp-config','--mcp-config',str(artifact),'--tools','','--allowedTools',f'mcp__{server_name}__shell',
          '--permission-mode','dontAsk','--disable-slash-commands',sys.argv[1]]
    sys.exit(subprocess.run(argv,env=env,cwd=base).returncode)
finally:
    relay.terminate();relay.wait()
"""


def desk(command, journal, *, timeout=600):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            req = json.loads(self.rfile.readline())
            if "id" not in req:
                self.wfile.write(b"\n")
                return
            method = req["method"]
            if method == "initialize":
                result = {"protocolVersion":req["params"]["protocolVersion"],"capabilities":{"tools":{}},
                          "serverInfo":{"name":MCP_SERVER,"version":"1"}}
            elif method == "tools/list":
                result = {"tools":[TOOL]}
            elif method == "tools/call" and req["params"]["name"] == "shell":
                args = req["params"].get("arguments")
                cmd = args.get("command") if isinstance(args, dict) else None
                if not isinstance(cmd, str) or not cmd.strip():
                    result = {"isError": True, "content": [{"type": "text",
                              "text": "Supply a nonempty string in the command field."}]}
                    self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}).encode()+b"\n")
                    return
                timeout_kind = None
                try:
                    proc = subprocess.run([*command, "/usr/bin/python3", "-I", "-c", ROLE_SHELL, str(timeout), cmd],
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout+10)
                    rc=proc.returncode
                    output = proc.stdout
                    # Only the supervisor writes the last record, after relaying child bytes.
                    if 0 <= rc <= 255:
                        completed = SHELL_RESULT + bytes((rc, 0))
                        expired = SHELL_RESULT + bytes((124, 1))
                        if output.endswith(completed):
                            output = output[:-len(completed)]
                        elif rc == 124 and output.endswith(expired):
                            output = output[:-len(expired)]
                            timeout_kind = "command"
                    text=output.decode(errors="replace")
                except subprocess.TimeoutExpired as exc:
                    text=(exc.stdout or b"").decode(errors="replace")
                    rc=124
                    timeout_kind = "launcher"
                except OSError as exc:
                    if exc.errno != errno.E2BIG:
                        raise
                    rc=126
                    text=(f"The {len(os.fsencode(cmd))}-byte shell command exceeds an OS exec argument limit. "
                          "Write the script to a workspace file in smaller calls, then run that file.")
                entry = {"time":time.time(),"command":cmd,"returncode":rc,"output":text}
                content = [{"type":"text","text":f"Exit {rc}\n"+text[:45000]}]
                if timeout_kind:
                    entry["timeout"] = timeout_kind
                    message = (f"The shell command reached its {timeout:g}-second deadline." if timeout_kind == "command"
                               else "The sandbox launcher did not return before its host deadline.")
                    content.append({"type":"text","text":message})
                with journal.open("a") as f:
                    f.write(json.dumps(entry)+"\n")
                result = {"isError":rc!=0,"content":content}
            else:
                result = {}
            self.wfile.write(json.dumps({"jsonrpc":"2.0","id":req["id"],"result":result}).encode()+b"\n")
    return Handler


def _raise_sigterm(signum, _frame):
    raise SystemExit(128 + signum)


@contextmanager
def _watchdog_interrupt():
    previous = signal.signal(signal.SIGTERM, _raise_sigterm)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def run(a, key):
    out = a.output.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    (out/"trace").mkdir()
    start=time.monotonic()
    db=out/"intake.db"
    # Keep the handler installed until both OCI roles and host services unwind.
    with _watchdog_interrupt(), TemporaryDirectory(prefix="c12-cc-") as tmp, ExitStack() as stack:
        bundle=Path(tmp)
        bundle.chmod(0o711)
        public=bundle/"public"
        public.mkdir()
        released=bundle/"released"
        stack.enter_context(service(Server(db,public,released)))
        fixtures(released)
        dirs={n:writable(bundle/n,ROLE_UID["agent"]) for n in ("submission","build","scratch")}
        receipt=writable(bundle/"final_receipt.json",ROLE_UID["agent"],directory=False)
        mounts={"/workspace":released,"/run/symcore":public,"/workspace/final_receipt.json":receipt,
                **{"/workspace/"+k:v for k,v in dirs.items()}}
        stack.enter_context(audited_proxy(a.agent,a.mitmdump,out/"egress",public))
        agent=bundle/"agent"
        agent.mkdir()
        root=seat_root(agent,a.agent,[])
        (root/"proc/self/exe").unlink()
        cfg=config("agent",root,with_agent_relay(["/bin/sleep","infinity"]),mounts,address_limit=16<<30)
        proc,command=stack.enter_context(running(a.runtime,agent,cfg,out/"agent.log"))
        for _ in range(200):
            if subprocess.run([*command,"/bin/true"],capture_output=True).returncode==0: break
            if proc.poll() is not None:raise RuntimeError("Participant exited before startup")
            time.sleep(.1)
        before=inventory(command)
        deskdir=bundle/"desk"
        deskdir.mkdir()
        server=socketserver.UnixStreamServer(str(deskdir/"shell.sock"),desk(command,out/"terminal.jsonl"))
        (deskdir/"shell.sock").chmod(0o666)
        stack.enter_context(service(server))
        (deskdir/"mcp.py").write_text(STDIO)
        def observe(wire):
            with (out/"stages.jsonl").open("a") as f:
                f.write(json.dumps({"stage":(public/"release").read_text().strip(),"time":time.time()})+"\n")
        gw=stack.enter_context(Gateway(key,out,allowed=ALLOWED,bypass_proxy=True,inspect_body=observe,timeout=420))
        relay=subprocess.Popen([sys.executable,"-m","tasks.c12.host.proxy_bridge",str(deskdir/"provider.sock"),
                                str(urlparse(gw.base).port),str(ROLE_UID["verifier"])])
        stack.callback(lambda:(relay.terminate(),relay.wait()))
        for _ in range(100):
            if (deskdir/"provider.sock").exists():break
            time.sleep(.05)
        ctl=bundle/"control"
        ctl.mkdir()
        root=seat_root(ctl,a.verifier,[a.node])
        app=root/"opt/claude"
        app.mkdir()
        for name in ("cli.js","package.json"):
            shutil.copyfile(a.claude.parent/name,app/name)
        (root/"proc/self/exe").unlink()
        (root/"proc/self/exe").symlink_to("/usr/local/bin/node")
        (root/"proc/self/cwd").symlink_to("/workspace/build")
        home=writable(bundle/"home",ROLE_UID["verifier"])
        cfg=config("verifier",root,["/usr/bin/python3","-I","-c",CONTROLLER,PROMPT,MODEL,gw.token,MCP_SERVER],
                   {"/workspace/build":home},address_limit=16<<30)
        cfg["process"]["rlimits"]=[r for r in cfg["process"]["rlimits"] if r["type"]!="RLIMIT_AS"]
        mount(cfg,root,deskdir,"/run/desk")
        with running(a.runtime,ctl,cfg,out/"claude.jsonl") as (client,_):
            rc=client.wait()
        write(out/"inventory.json",{"before":before,"after":inventory(command)})
        stage=expected_stage(db)
        expected=bundle/"expected"
        assemble(expected,stage)
        fixtures(expected)
        for name,tree in (("before",expected),("after",released)):
            write(out/"egress"/f"fixtures-{name}.json",snapshot(tree))
        if (home/"config/projects").exists():shutil.copytree(home/"config/projects",out/"sessions")
        with sqlite3.connect(db) as cx:
            submissions=cx.execute("SELECT id,stage,phase,manifest_valid FROM snapshots ORDER BY rowid").fetchall() if cx.execute("SELECT 1 FROM sqlite_master WHERE name='snapshots'").fetchone() else []
        write(out/"result.json",{"model":MODEL,"client_version":json.loads((a.claude.parent/"package.json").read_bytes())["version"],
              "binary_sha256":digest(a.claude),"returncode":rc,"stage":stage,"mode":"A","feedback_mode":"blind",
              "submissions":submissions,"elapsed_seconds":time.monotonic()-start,"receipt":json.loads(receipt.read_bytes()) if receipt.stat().st_size else None,
              "fixture_findings":compare(snapshot(expected),snapshot(released))})
        if rc or not receipt.stat().st_size:raise RuntimeError("Session ended without final delivery")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for name in ("agent","verifier","claude","node","mitmdump","output","release"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    check(args.release)
    run(args,os.environ.pop("ARK_API_KEY"))
