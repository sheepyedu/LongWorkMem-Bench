"""Run the two pinned native clients against an isolated desk and private gateway."""

from contextlib import ExitStack
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .desk import Desk
from .native_io import BUILD, ROOT, now, write_jsonl
from .replay import replay as replay_public
from .vault import Vault
from .scenario import Instance, digest, wire
from .gateway import ENDPOINTS,Gateway,serve as serve_gateway
from .mcp import serve as serve_tools

PORT=46118
CONTEXT_SIZE=180_000
COMPACT_AT=158_000
FIXTURES=BUILD/"native-fixture"
LOCAL_SYSTEM="/usr/local/bin:/usr/bin:/bin"
DOCKER=shutil.which("docker") or "docker"
PARTICIPANT=ROOT/"participant"/"TASK.md"
KEY_NAMES={"codex":"OPENAI_API_KEY","claude":"ARK_API_KEY"}
CODEX_REASONING_EFFORTS=("high","xhigh")


def system_path(path):
    real=Path(path).resolve()
    if "mount-data" in real.parts or real.parts[:2]==("/","mnt"):
        raise ValueError("S2 runtime paths must stay on the system disk")
    return real


def codec_catalog(path):
    data=json.loads(path.read_bytes())
    cards=[entry for entry in data["models"] if entry.get("slug")=="gpt-6.1-terra"]
    if len(cards)!=1:
        raise ValueError("The Codex model catalogue must contain one gpt-6.1-terra record")
    selected=cards[0]
    selected["context_window"]=CONTEXT_SIZE
    selected["max_context_window"]=CONTEXT_SIZE
    return wire({"models":[selected]})


class Client:
    def __init__(self,family,executable,catalog,output,sockets,reasoning):
        self.family=family
        self.reasoning=reasoning
        self.executable=system_path(executable)
        self.output=output
        self.sockets=sockets
        self.home=output/"client-home"
        self.work=output/"client-work"
        self.public=output/"client-contract"
        for p in (self.home,self.work,self.public):
            p.mkdir(exist_ok=True,mode=0o700)
        (self.home/".codex").mkdir(exist_ok=True)
        for owned in (self.home,self.work,self.home/".codex"):
            os.chown(owned,65534,65534)
        self.public.chmod(0o755)
        (self.public/"relay.py").write_bytes((ROOT/"native_relay.py").read_bytes())
        (self.public/"mcp_client.py").write_bytes((ROOT/"bridge_client.py").read_bytes())
        (self.public/"TASK.md").write_bytes(PARTICIPANT.read_bytes())
        if family=="codex":
            (self.public/"catalog.json").write_bytes(codec_catalog(catalog))
        else:
            (self.public/"mcp.json").write_bytes(wire({"mcpServers":{"fab":{
                "type":"stdio","command":"/usr/local/bin/python3","args":["/contract/mcp_client.py","/gate/tools.sock"],
            }}}))
        # The contract contains only the participant-facing files. The
        # isolated uid must be able to read them even when the trusted
        # coordinator launched with a private umask.
        for public_file in self.public.iterdir():
            public_file.chmod(0o644)

    def args(self,session):
        family=self.family
        model=ENDPOINTS[family][1]
        if family=="claude":
            from .contract import TOOLS_PUBLIC as TOOLS
            return ["/runner","--bare","-p","--verbose","--output-format","stream-json","--model",model,
                    "--tools","","--strict-mcp-config","--setting-sources","","--mcp-config","/contract/mcp.json",
                    "--allowedTools",*(f"mcp__fab__{tool}" for tool in TOOLS),
                    *(("--resume",session) if session else ())]
        from .contract import TOOLS_PUBLIC as TOOLS
        arg=["/runner","exec","--json","--skip-git-repo-check","--sandbox","read-only","-m",model,
             "--disable","shell_tool","--disable","unified_exec","--disable","goals",
             "--disable","multi_agent","--disable","apps"]
        config={
            "model_reasoning_effort":self.reasoning,"approval_policy":"never","web_search":"disabled",
            "model_provider":"fab","model_providers.fab.name":"Fab local relay",
            "model_providers.fab.base_url":f"http://127.0.0.1:{PORT}/v1",
            "model_providers.fab.env_key":"OPENAI_API_KEY","model_providers.fab.wire_api":"responses",
            "model_providers.fab.request_max_retries":2,"model_providers.fab.stream_max_retries":2,
            "model_provider": "fab", "model_catalog_json":"/contract/catalog.json",
            "model_supports_reasoning_summaries":True,"model_reasoning_summary":"auto",
            "model_context_window":CONTEXT_SIZE,"model_auto_compact_token_limit":COMPACT_AT,
            "mcp_servers.fab.command":"/usr/local/bin/python3",
            "mcp_servers.fab.args":["/contract/mcp_client.py","/gate/tools.sock"],
            "mcp_servers.fab.cwd":"/work","mcp_servers.fab.required":True,
            "mcp_servers.fab.default_tools_approval_mode":"approve",
            "mcp_servers.fab.tool_timeout_sec":120,"mcp_servers.fab.enabled_tools":list(TOOLS),
            "sandbox_mode":"read-only",
        }
        for name,value in config.items():
            arg+=["-c",name+"="+json.dumps(value)]
        return [*arg,"resume",session,"-"] if session else [*arg,"-"]

    def environment(self,local):
        env={"PATH":LOCAL_SYSTEM,"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","HOME":"/home/operator",
             "USER":"operator","CI":"true","TOKIO_WORKER_THREADS":"4","RAYON_NUM_THREADS":"4","TMPDIR":"/tmp","PYTHONDONTWRITEBYTECODE":"1"}
        if self.family=="codex":
            return {**env,"OPENAI_API_KEY":local,"CODEX_HOME":"/home/operator/.codex"}
        model=ENDPOINTS["claude"][1]
        return {**env,"ANTHROPIC_BASE_URL":f"http://127.0.0.1:{PORT}","ANTHROPIC_AUTH_TOKEN":local,
                "ANTHROPIC_MODEL":model,"ANTHROPIC_DEFAULT_HAIKU_MODEL":model,
                "ANTHROPIC_DEFAULT_SONNET_MODEL":model,"ANTHROPIC_DEFAULT_OPUS_MODEL":model,
                "CLAUDE_CODE_AUTO_COMPACT_WINDOW":str(CONTEXT_SIZE),
                "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE":str(round(COMPACT_AT*100/CONTEXT_SIZE)),
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1","DISABLE_AUTOUPDATER":"1",
                "ENABLE_TOOL_SEARCH":"false","MCP_TOOL_TIMEOUT":"120000","API_TIMEOUT_MS":"300000"}

    def isolation(self,command,environment,container=None):
        image = "lwmb-s2-seat:1"
        invocation=[DOCKER,"run","--rm","-i","--network","none","--read-only","--user","65534:65534",
                    "--pids-limit","512",
                    "--tmpfs","/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--workdir","/work",
                    "--label","benchmark=fab-s2"]
        if container is not None:
            invocation+=["--name",container]
        for source,target,readonly in (
            (self.home,"/home/operator",False),(self.work,"/work",False),
            (self.public,"/contract",True),(self.sockets,"/gate",True),
            (self.executable,"/runner",True),
        ):
            bind=f"type=bind,source={source},target={target}"
            invocation+=["--mount",bind+(",readonly" if readonly else "")]
        for key in environment:
            invocation+=["--env",key]
        return [*invocation,"--entrypoint",command[0],image,*command[1:]]

    def prove_isolation(self,local):
        probe=(
            "import os,socket; "
            "assert os.getuid()==65534; assert socket.if_nameindex()==[(1,'lo')]; "
            "assert next(s for s in open('/proc/self/status') if s.startswith('CapEff')).split()[1]=='0000000000000000'; "
            "assert not os.path.exists('/root/orca'); "
            "assert not os.path.exists('/contract/score.py'); "
            "assert not os.path.exists('/gate/fab_vault.sqlite'); "
            "assert len(os.listdir('/gate'))==2; "
            "assert not any(os.environ.get(k,'').startswith(('sk-','ark-')) "
            "for k in ('OPENAI_API_KEY','ARK_API_KEY','ANTHROPIC_AUTH_TOKEN')); "
            "assert os.access('/contract/TASK.md',os.R_OK)"
        )
        env=self.environment(local)
        proc=subprocess.run(self.isolation(["/usr/local/bin/python3","-c",probe],env),env=env,
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        if proc.returncode!=0:
            raise RuntimeError("Filesystem/network isolation failed: "+proc.stderr.decode(errors="replace")[:500])
        return True

    def invoke(self,prompt,stem,local,session,timeout=3300):
        env=self.environment(local)
        container=f"fab-{self.family}-{digest(str(self.output))[:12]}-{stem.lower()}"
        command=self.isolation(["/usr/local/bin/python3","/contract/relay.py",*self.args(session)],env,container)
        outpath=self.output/"native"/(stem+".jsonl")
        errpath=self.output/"native"/(stem+".stderr")
        with outpath.open("xb") as out,errpath.open("xb") as err:
            proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=out,stderr=err,
                                  env=env,start_new_session=True)
            try:
                proc.communicate(prompt.encode(),timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
                subprocess.run([DOCKER,"rm","-f",container],env={"PATH":LOCAL_SYSTEM},
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
        identity=self.identity(outpath,session)
        return proc.returncode,identity

    def identity(self,path,previous=None):
        for row in events(path):
            if row.get("type")=="thread.started" and row.get("thread_id"):
                return row["thread_id"]
            if row.get("session_id"):
                return row["session_id"]
        return previous


def events(path):
    if not path.is_file():
        return
    with path.open("rb") as stream:
        for line in stream:
            try:
                value=json.loads(line)
            except (UnicodeError,ValueError):
                continue
            if isinstance(value,dict):
                yield value


def coordinator(family,executable,catalog,output,*,vault_path,source_model,instance=Instance(),key="",stub=None,windows=80,freeze=None,resume=False,
                reasoning_effort=None):
    if reasoning_effort is not None and (family!="codex" or reasoning_effort not in CODEX_REASONING_EFFORTS):
        raise ValueError("Reasoning effort selection supports high or xhigh for Codex")
    reasoning=(reasoning_effort or "high") if family=="codex" else "provider"
    output=system_path(output)
    if resume:
        if not output.is_dir() or not any(events(output/"client-events.jsonl")):
            raise ValueError("No native session there to resume")
        if (output/"completed.json").exists():
            raise ValueError("That native operating year is complete")
    else:
        output.mkdir(parents=True,exist_ok=False,mode=0o700)
    (output/"native").mkdir(exist_ok=True)
    journal = output/"desk-events.jsonl"
    if resume:
        desk = replay_public(journal, vault_path, source_model, instance, complete=False)
        desk.vault = Vault(vault_path, json.loads(source_model.read_bytes())["wafer"], instance)
        desk.journal = journal
    else:
        desk = Desk(instance, Vault(vault_path, json.loads(source_model.read_bytes())["wafer"], instance), journal)
    sent=output/"client-events.jsonl"
    version=subprocess.check_output([str(executable),"--version"],env={"PATH":LOCAL_SYSTEM,"HOME":str(output)},text=True).strip()
    record={"family":family,"model":ENDPOINTS[family][1],"endpoint":ENDPOINTS[family][0],
            "native_version":version,"fixture":stub is not None,"requested_windows":windows,
            "context_window":CONTEXT_SIZE,"native_compact_target":COMPACT_AT,"reasoning":reasoning,
            "protocol":"Responses" if family=="codex" else "Anthropic-to-OpenAI chat completion over ARK v3",
            "freeze":freeze,"started":now()}
    if resume:
        previous=json.loads((output/"run.json").read_bytes())
        for k in ("family","model","endpoint","native_version","freeze","fixture","reasoning"):
            if previous[k]!=record[k]:
                raise ValueError("Resume requires the same frozen client, solver and model source")
    else:
        (output/"run.json").write_bytes(wire(record))
    attempts=list(events(sent))
    session=None
    for row in attempts:
        if row.get("native_session"):
            session=row["native_session"]
    started=time.monotonic()
    with ExitStack() as stack:
        sockets=Path(stack.enter_context(TemporaryDirectory(prefix="fab-socks-",dir="/tmp")))
        gate=Gateway(family,output,lambda:desk.window,key=key,stub=stub,
                     reasoning_effort=reasoning if family=="codex" else None)
        if resume:
            gate.counter=max((r["id"] for r in events(gate.log_path)),default=0)
            path_candidates=[int(p.name.split(".")[0]) for p in gate.archives.glob("*.gz")
                             if p.name.split(".")[0].isdigit()]
            gate.counter=max(gate.counter,max(path_candidates,default=0))
        stack.enter_context(serve_gateway(sockets/"model.sock",gate))
        stack.enter_context(serve_tools(sockets/"tools.sock",desk))
        sockets.chmod(0o755)
        for channel in sockets.iterdir():
            channel.chmod(0o666)
        native=Client(family,executable,catalog,output,sockets,reasoning)
        native.prove_isolation(gate.local)
        (output/"isolation.json").write_bytes(wire({"verified":True,"mode":"Docker run as an unprivileged user with no network and a private filesystem",
                                                   "network_interfaces":["lo"],"only_capabilities":["tool socket","model socket"]}))
        for path in sorted((output/"native").glob("*.jsonl")):
            found=native.identity(path)
            if session is None and found:
                session=found
            elif found and found!=session:
                raise RuntimeError("Recorded native trace has multiple session identifiers")
        while len(desk.receipts)<windows:
            panel=desk.open() if desk.sealed else desk.status()
            w=panel["window"]
            previous=[row for row in attempts if row["window"]==w]
            first_attempt=max((r.get("attempt",0) for r in previous),default=0)+1
            initial=w==1 and not session
            document=PARTICIPANT.read_text()+"\n\n" if initial else ""
            prompt = (document + f"Operate Fab Yield Lab Window {w:02}. Use only Fab MCP operations. "
                      "Your operating job is to deliver qualified customer orders on time while protecting yield and capacity. "
                      "In a production window, review current orders and WIP, then stage any releases, interventions "
                      "or engineering work that the operation needs before you seal. End after the seal. "
                      "During a debrief, inspect the review and update your notebook before sealing.\n\n"
                      "Current handover\n" + wire(panel).decode())
            for attempt in range(first_attempt,first_attempt+3):
                write_jsonl(sent,{"window":w,"kind":"invoke","time":now(),"attempt":attempt,
                                  "native_session":session})
                stem=f"W{w:02}-attempt-{attempt}"
                rc,identity=native.invoke(prompt,stem,gate.local,session)
                write_jsonl(sent,{"window":w,"kind":"native_exit","time":now(),"attempt":attempt,
                                  "native_session":identity,"exit_code":rc,"accepted_seal":desk.sealed})
                if session and identity and session!=identity:
                    raise RuntimeError("The native client replaced a persistent session")
                session=identity
                if desk.sealed and session:
                    break
                errors=[r for r in events(gate.log_path) if r["window"]==w and r.get("upstream")]
                if errors and errors[-1]["status"] in (401,402,403,404):
                    raise RuntimeError(f"{family} provider returned HTTP {errors[-1]['status']} in W{w:02}; inspect the private trace")
                if not session:
                    time.sleep(1)
                    continue
                prompt = (f"Window {w:02} is still open. Deliver qualified orders on time. "
                          "Resolve any rejection and stage any needed production actions before sealing. End after the receipt.")
            if not desk.sealed:
                raise RuntimeError(f"No seal accepted by {family} in W{w:02}; journal is resumable")
        summary={"finished":now(),"session":session,"windows":len(desk.receipts),"requests":gate.counter,
                 "elapsed_s":round(time.monotonic()-started,3),"receipts_sha256":digest(desk.receipts)}
    (output/"commitments.json").write_bytes(wire(desk.receipts))
    ledger=wire(desk.factory.ledger())
    with gzip.open(output/"annual-ledger.json.gz","wb") as store:
        store.write(ledger)
    summary["annual_ledger_sha256"]=hashlib.sha256(ledger).hexdigest()
    provisional=output/"completed.tmp"
    provisional.write_bytes(wire(summary))
    provisional.replace(output/"completed.json")
    return summary


def main():
    from .admission import verify

    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("family", choices=ENDPOINTS)
    arg.add_argument("executable", type=Path)
    arg.add_argument("output", type=Path)
    arg.add_argument("--catalog", type=Path)
    arg.add_argument("--certificate", type=Path, required=True)
    arg.add_argument("--resume", action="store_true")
    opts = arg.parse_args()
    frozen = verify(opts.certificate, opts.family, opts.executable, opts.catalog)
    key = os.environ.get(KEY_NAMES[opts.family], "")
    if not key:
        if sys.stdin.isatty():
            import getpass
            key = getpass.getpass("Provider access token: ").strip()
        else:
            key = sys.stdin.readline().strip()
    if not key:
        raise ValueError("No credential provided to the trusted runner")
    report = coordinator(opts.family, opts.executable, opts.catalog, opts.output, key=key,
                         vault_path=Path(frozen["vault"]), source_model=Path(frozen["source"]),
                         freeze=frozen["certificate_sha256"], resume=opts.resume,
                         reasoning_effort="high" if opts.family == "codex" else None)
    print(wire(report).decode())


if __name__ == "__main__":
    main()
