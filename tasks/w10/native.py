"""Drive native Codex and Claude Code through the frozen OmniTax office."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import selectors
import signal
import subprocess
import tempfile
import time

from . import case as c
from .contracts import wire
from .corpus import Corpus
from .gateway import ENDPOINTS, Gateway, serve as serve_model
from .score import grade
from .session import Session, append, now, read_events
from .sources import sha256
from .toolserver import Bridge, TOOLS, serve as serve_tools

UID = 65534
DOCKER = shutil.which("docker") or "docker"
ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
IMAGE = "omnitax-w10-seat:1"
PORT = 46118
CONTEXT = 300_000
COMPACT_AT = 270_000
PORTFOLIO_CONTEXT = (420_000,380_000)
CLIENT_CONFIG = Path(__file__).parent / "participant"
KEYS = {"codex":"OPENAI_API_KEY", "claude":"ARK_API_KEY"}
PROMPT = (
    "Operate the OmniTax office for open decision window {number}. Use desk tools to read "
    "/desk/TASK.md, round_{number}/tax_panel.json, round_{number}/agenda.md and, as needed, "
    "round_{number}/delta_manifest.json. Investigate, reconcile the support and sign your decisions "
    "in decisions/round_{number}_commit.json. Use your persistent notes and the dated originals. "
    "Call submit_commit to freeze the filing and finish this turn once accepted."
)
RETRY = (
    "Window {number} is still open. Check the current draft or recent tool result, continue the same work "
    "and use submit_commit. Finish this turn as soon as your filing is accepted."
)


def system_path(path):
    resolved = Path(path).resolve()
    if any(part in {"mount-data","mnt"} for part in resolved.parts):
        raise ValueError("The benchmark uses server system disk paths")
    return resolved


def bind(source, target, readonly=True):
    return ["--mount", f"type=bind,source={source},target={target}" + (",readonly" if readonly else "")]


def sandbox(name, image, workdir, memory="1g"):
    return [DOCKER, "run", "--rm", "-i", "--network", "none", "--read-only",
            "--pids-limit", "384", "--memory", memory, "--user", f"{UID}:{UID}",
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,mode=1777,size=128m",
            "--workdir", workdir, "--name", name, "--label", "benchmark=omnitax-w10"]


def stop(name):
    subprocess.run([DOCKER, "rm", "-f", name], env=ENV,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def safe_tag(folder):
    return hashlib.sha256(os.fsencode(folder)).hexdigest()[:12]


def bounded_output(proc, seconds=42, head_size=36_000, tail_size=12_000):
    """Drain the isolated command while bounding trusted-host memory usage."""
    head, tail = bytearray(), bytearray()
    total = 0
    deadline = time.monotonic()+seconds
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while time.monotonic() < deadline:
            timeout = max(0, deadline-time.monotonic())
            if not selector.select(timeout):
                break
            chunk = os.read(proc.stdout.fileno(),65_536)
            if not chunk:
                break
            total += len(chunk)
            leading = max(0,head_size-len(head))
            head.extend(chunk[:leading])
            tail.extend(chunk[leading:])
            if len(tail)>tail_size:
                del tail[:-tail_size]
    try:
        proc.wait(timeout=max(0,deadline-time.monotonic()))
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait()
    finally:
        proc.stdout.close()
    omitted = total > head_size + tail_size
    message = bytes(head) + (b"\n[output truncated; narrow the command]\n" if omitted else b"") + bytes(tail)
    return {"exit_status":proc.returncode,"output":message.decode(errors="replace"),"truncated":omitted}


class Workbench:
    def __init__(self, desk, image):
        self.image = image
        self.name = f"omnitax-book-{safe_tag(desk.root)}"
        command = sandbox(self.name, image, "/desk")
        for source, target, readonly in ((desk.books,"/desk",True), (desk.notes,"/desk/notes",False),
                                         (desk.decisions,"/desk/decisions",False)):
            command += bind(source,target,readonly)
        command += ["--detach", "--entrypoint", "/bin/sleep", image, "infinity"]
        subprocess.run(command, env=ENV, stdout=subprocess.DEVNULL, check=True, timeout=30)

    def close(self):
        stop(self.name)

    def __call__(self, command):
        # Supply the short command through a file so stdout can drain as the shell starts.
        with tempfile.TemporaryFile() as script:
            script.write(command.encode())
            script.seek(0)
            proc = subprocess.Popen(
                [DOCKER,"exec","-i",self.name,"/usr/bin/timeout","--kill-after=1s","32s",
                 "/bin/bash","--noprofile","--norc","-s"],
                stdin=script,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=ENV,start_new_session=True,
            )
            return bounded_output(proc)

    def isolation(self):
        command = r"""python - <<'EOF'
import os, socket
assert os.getuid() == 65534
assert 'CapEff:\t0000000000000000' in open('/proc/self/status').read()
assert socket.if_nameindex() == [(1,'lo')]
assert sorted(os.listdir('/desk/round_5')) == ['investigations']
assert not os.path.exists('/gate/tools.sock')
assert not os.path.exists('/desk/index.json')
assert not os.path.exists('/desk/provenance_manifest.json')
assert not os.path.exists('/root/orca')
assert not os.path.exists('/mount-data')
assert not any(k in os.environ for k in ('OPENAI_API_KEY', 'ARK_API_KEY', 'ANTHROPIC_AUTH_TOKEN'))
with open('/desk/notes/.isolation-probe','w') as stream: stream.write('ok')
os.remove('/desk/notes/.isolation-probe')
try:
    open('/desk/round_5/test','w')
except OSError:
    pass
else:
    raise AssertionError('released books are writable')
print('offline workbench isolation verified')
EOF
"""
        result = self(command)
        if result["exit_status"] or "offline workbench isolation verified" not in result["output"]:
            raise RuntimeError("Workbench isolation failed: " + result["output"][:700])


class Client:
    def __init__(self, family, executable, catalog, output, sockets, image, context, compact_at):
        self.family, self.executable = family, system_path(executable)
        self.output, self.sockets, self.image = output, sockets, image
        self.model = ENDPOINTS[family][1]
        self.context, self.compact_at = context, compact_at
        self.home, self.contract = output/"native-home",output/"contract"
        self.home.mkdir(mode=0o700)
        self.contract.mkdir(mode=0o755)
        os.chown(self.home,UID,UID)
        for file in ("mcp_client.py","relay.py"):
            shutil.copyfile(CLIENT_CONFIG/file,self.contract/file)
        if family == "codex":
            dot_codex = self.home / ".codex"
            dot_codex.mkdir(mode=0o700)
            os.chown(dot_codex, UID, UID)
        if family == "claude":
            (self.contract/"mcp.json").write_bytes(wire({"mcpServers":{"omnitax":{
                "type":"stdio","command":"/usr/local/bin/python3",
                "args":["/contract/mcp_client.py","/gate/tools.sock"]}}}))
        else:
            cards = json.loads(Path(catalog).read_bytes())["models"]
            terra = next(card for card in cards if card.get("slug")==self.model)
            if self.context > terra.get("max_context_window",terra["context_window"]):
                raise ValueError("Portfolio context exceeds the supplied Terra catalog")
            terra.update(context_window=self.context, max_context_window=self.context, tool_mode="direct",
                         supports_search_tool=False, use_responses_lite=False)
            (self.contract/"catalog.json").write_bytes(wire({"models":[terra]}))
        for file in self.contract.iterdir():
            file.chmod(0o444)

    def args(self, prior):
        if self.family == "claude":
            args = ["/runner","--bare","-p","--verbose","--output-format","stream-json",
                    "--model",self.model,"--tools","","--strict-mcp-config","--setting-sources","",
                    "--mcp-config","/contract/mcp.json","--allowedTools",
                    *(f"mcp__omnitax__{tool}" for tool in TOOLS)]
            return args + (["--resume",prior] if prior else [])
        args = ["/runner","exec","--json","--skip-git-repo-check","--sandbox","read-only","-m",self.model,
                "--disable","shell_tool","--disable","unified_exec","--disable","goals",
                "--disable","multi_agent","--disable","apps"]
        endpoint = f"http://127.0.0.1:{PORT}/v1"
        config = {
            "model_reasoning_effort":"high","approval_policy":"never","web_search":"disabled",
            "model_provider":"omnitax","model_providers.omnitax.name":"OmniTax local relay",
            "model_providers.omnitax.base_url":endpoint,"model_providers.omnitax.env_key":"OPENAI_API_KEY",
            "model_providers.omnitax.wire_api":"responses","model_providers.omnitax.request_max_retries":2,
            "model_providers.omnitax.stream_max_retries":2,
            "model_catalog_json":"/contract/catalog.json","model_supports_reasoning_summaries":True,
            "model_reasoning_summary":"auto","model_context_window":self.context,"model_auto_compact_token_limit":self.compact_at,
            "mcp_servers.omnitax.command":"/usr/local/bin/python3",
            "mcp_servers.omnitax.args":["/contract/mcp_client.py","/gate/tools.sock"],
            "mcp_servers.omnitax.required":True,"mcp_servers.omnitax.default_tools_approval_mode":"approve",
            "mcp_servers.omnitax.tool_timeout_sec":120,"mcp_servers.omnitax.enabled_tools":list(TOOLS),
            "mcp_servers.omnitax.omit_tools_from":["code_mode","deferred"],"sandbox_mode":"read-only",
        }
        for key,value in config.items():
            args += ["-c",key+"="+json.dumps(value)]
        return args + (["resume",prior,"-"] if prior else ["-"])

    def env(self, local):
        base = {**ENV,"HOME":"/home/operator","USER":"operator","TMPDIR":"/tmp","CI":"true",
                "PYTHONDONTWRITEBYTECODE":"1","TOKIO_WORKER_THREADS":"4","RAYON_NUM_THREADS":"4"}
        if self.family == "codex":
            return {**base,"OPENAI_API_KEY":local,"CODEX_HOME":"/home/operator/.codex"}
        return {**base,"ANTHROPIC_BASE_URL":f"http://127.0.0.1:{PORT}","ANTHROPIC_AUTH_TOKEN":local,
                "ANTHROPIC_MODEL":self.model,"ANTHROPIC_DEFAULT_HAIKU_MODEL":self.model,
                "ANTHROPIC_DEFAULT_SONNET_MODEL":self.model,"ANTHROPIC_DEFAULT_OPUS_MODEL":self.model,
                "CLAUDE_CODE_AUTO_COMPACT_WINDOW":str(self.context),
                "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE":str(round(self.compact_at*100/self.context)),
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1","DISABLE_AUTOUPDATER":"1",
                "ENABLE_TOOL_SEARCH":"false","MCP_TOOL_TIMEOUT":"120000","API_TIMEOUT_MS":"300000"}

    def docker(self, name, env, entry, *args):
        command = sandbox(name, self.image, "/home/operator", "2g")
        for source,target,readonly in ((self.home,"/home/operator",False), (self.sockets,"/gate",True),
                                        (self.contract,"/contract",True), (self.executable,"/runner",True)):
            command += bind(source,target,readonly)
        for key in env:
            command += ["--env",key]
        return [*command,"--entrypoint",entry,self.image,*args]

    def isolation(self, local):
        probe = ("import os,socket; assert os.getuid()==65534; "
                 "assert socket.if_nameindex()==[(1,'lo')]; assert not os.path.exists('/root/orca'); "
                 "assert not os.path.exists('/desk/TASK.md'); "
                 "assert sorted(os.listdir('/gate'))==['model.sock','tools.sock']; "
                 "assert not any(os.environ.get(k,'').startswith(('sk-','ark-')) "
                 "for k in ('OPENAI_API_KEY','ARK_API_KEY','ANTHROPIC_AUTH_TOKEN'))")
        env = self.env(local)
        command = self.docker(f"omnitax-probe-{safe_tag(self.output)}",env,"/usr/local/bin/python3","-c",probe)
        subprocess.run(command,env=env,stdout=subprocess.DEVNULL,check=True,timeout=30)

    def invoke(self,prompt,stem,local,prior,timeout):
        name = f"omnitax-{self.family}-{safe_tag(self.output)}-{stem}"
        env = self.env(local)
        cmd = self.docker(name,env,"/usr/local/bin/python3","/contract/relay.py",*self.args(prior))
        stdout_path = self.output/"native"/(stem+".jsonl")
        with stdout_path.open("xb") as stdout, (self.output/"native"/(stem+".stderr")).open("xb") as stderr:
            run = subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr,start_new_session=True)
            try:
                run.communicate(prompt.encode(),timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(run.pid,signal.SIGKILL)
                run.wait()
                stop(name)
        identity = prior
        with stdout_path.open("rb") as file:
            for row in file:
                try:
                    event = json.loads(row)
                except (UnicodeError,ValueError):
                    continue
                if event.get("type")=="thread.started" and event.get("thread_id"):
                    identity = event["thread_id"]
                    break
                if event.get("session_id"):
                    identity = event["session_id"]
                    break
        return run.returncode,identity


def run(family, executable, catalog, corpus, output, *, image=IMAGE, key="", stub=None,
        timeout=3600, rounds=5, admission=None):
    output = system_path(output)
    output.mkdir(parents=True,mode=0o700)
    (output/"native").mkdir()
    progress = output/"client.jsonl"
    desk = Session(corpus,output/"desk",uid=UID)
    context,compact_at = PORTFOLIO_CONTEXT if desk.portfolio_enabled else (CONTEXT,COMPACT_AT)
    start = time.monotonic()
    argv = [str(system_path(executable)), "--version"]
    version = subprocess.check_output(argv,env={**ENV,"HOME":str(output)},text=True,timeout=20).strip()
    (output/"run.json").write_bytes(wire({"family":family,"provider_base":ENDPOINTS[family][0],"model":ENDPOINTS[family][1],
                                       "client_version":version,"reasoning":"high" if family=="codex" else "provider",
                                       "context_window":context,"compact_at":compact_at,"fixture":stub is not None,
                                       "admission":admission,"started_at":now()}))
    with ExitStack() as stack:
        sockets = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="omtx-",dir="/tmp")))
        sockets.chmod(0o755)
        gate = Gateway(family,output,lambda: desk.round,key,stub,reasoning_effort="high" if family=="codex" else None)
        work = Workbench(desk,image)
        stack.callback(work.close)
        work.isolation()
        stack.enter_context(serve_model(sockets/"model.sock",gate))
        (sockets/"model.sock").chmod(0o666)
        stack.enter_context(serve_tools(sockets/"tools.sock",Bridge(desk,work)))
        client = Client(family,executable,catalog,output,sockets,image,context,compact_at)
        client.isolation(gate.local)
        prior = None
        for number in range(1,rounds+1):
            desk.open()
            append(progress,{"event":"open","round":number,"time":now()})
            for attempt in range(1,4):
                prompt = (PROMPT if attempt==1 else RETRY).format(number=number)
                code, session = client.invoke(prompt,f"r{number}-a{attempt}",gate.local,prior,timeout)
                append(progress,{"event":"native_exit","round":number,"attempt":attempt,"result":code,
                                 "session":session,"time":now()})
                if prior and session != prior:
                    raise RuntimeError("Native session identity changed")
                prior = session
                if desk.phase=="committed":
                    break
                if not prior and attempt==3:
                    break
            if not prior or desk.phase!="committed":
                raise RuntimeError(f"{family} did not commit window {number}. See the local native and gateway journals.")
            state = desk.finalize()
            append(progress,{"event":"advance","state_sha256":state,"round":number,"time":now()})
        duration = time.monotonic()-start
        (output/"completed.json").write_bytes(wire({"duration_seconds":round(duration,3),"session":prior,
                                                   "model_requests":gate.counter,"rounds":rounds,"finished_at":now(),
                                                   "evaluation":grade(desk)}))
    return desk


def main():
    from .admission import validate_admission

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family",choices=ENDPOINTS)
    parser.add_argument("corpus",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--gate",type=Path,required=True)
    parser.add_argument("--client",type=Path,required=True)
    parser.add_argument("--catalog",type=Path)
    parser.add_argument("--image",default=IMAGE)
    parser.add_argument("--round-timeout",type=int,default=3600)
    args = parser.parse_args()
    if args.family == "codex" and not args.catalog:
        parser.error("Codex requires the Terra model catalog")
    key = os.environ.get(KEYS[args.family])
    if not key:
        parser.error(f"Set the trusted {KEYS[args.family]} environment variable")
    corpus = Corpus.load(system_path(args.corpus),verify=True)
    validate_admission(args.gate,corpus,args.image,args.family,args.client)
    run(args.family,args.client,args.catalog,corpus,args.output,image=args.image,key=key,
        timeout=args.round_timeout,admission=sha256(args.gate.read_bytes()))


if __name__ == "__main__":
    main()
