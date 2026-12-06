"""Run the two pinned native clients against an isolated desk and private gateway."""

from contextlib import ExitStack
from dataclasses import dataclass
import fcntl
import argparse
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from .casebook import SHIFTS, make
from .desk import Desk, now, read_jsonl, replay, write_jsonl
from .sources import ROOT, digest, wire
from .score import grade
from .protocol import TOOLS
from .gateway import ENDPOINTS,Gateway,serve as serve_gateway
from .mcp import serve as serve_tools

PORT=46118
CONTEXT_SIZE=180_000
COMPACT_AT=158_000
LOCAL_SYSTEM="/usr/local/bin:/usr/bin:/bin"
DOCKER=shutil.which("docker") or "docker"
PARTICIPANT=ROOT/"participant"/"TASK.md"
KEY_NAMES={"codex":"OPENAI_API_KEY","claude":"ARK_API_KEY"}


def system_path(path):
    real=Path(path).resolve()
    if "mount-data" in real.parts or real.parts[:2]==("/","mnt"):
        raise ValueError("W3 runtime paths must stay on the system disk")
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
    def __init__(self,family,executable,catalog,output,sockets,reasoning,image,handbook=None):
        self.family=family
        self.image=image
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
        (self.public/"TASK.md").write_bytes((handbook if handbook is not None else PARTICIPANT.read_text()).encode())
        if family=="codex":
            (self.public/"catalog.json").write_bytes(codec_catalog(catalog))
        else:
            (self.public/"mcp.json").write_bytes(wire({"mcpServers":{"harbor":{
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
            from .protocol import TOOLS
            return ["/runner","--bare","-p","--verbose","--output-format","stream-json","--model",model,
                    "--tools","","--strict-mcp-config","--setting-sources","","--mcp-config","/contract/mcp.json",
                    "--allowedTools",*(f"mcp__harbor__{tool}" for tool in TOOLS),
                    *(("--resume",session) if session else ())]
        from .protocol import TOOLS
        arg=["/runner","exec","--json","--skip-git-repo-check","--sandbox","read-only","-m",model,
             "--disable","shell_tool","--disable","unified_exec","--disable","goals",
             "--disable","multi_agent","--disable","apps"]
        config={
            "model_reasoning_effort":self.reasoning,"approval_policy":"never","web_search":"disabled",
            "model_provider":"harbor","model_providers.harbor.name":"Harbor local relay",
            "model_providers.harbor.base_url":f"http://127.0.0.1:{PORT}/v1",
            "model_providers.harbor.env_key":"OPENAI_API_KEY","model_providers.harbor.wire_api":"responses",
            "model_providers.harbor.request_max_retries":2,"model_providers.harbor.stream_max_retries":2,
            "model_catalog_json":"/contract/catalog.json",
            "model_supports_reasoning_summaries":True,"model_reasoning_summary":"auto",
            "model_context_window":CONTEXT_SIZE,"model_auto_compact_token_limit":COMPACT_AT,
            "mcp_servers.harbor.command":"/usr/local/bin/python3",
            "mcp_servers.harbor.args":["/contract/mcp_client.py","/gate/tools.sock"],
            "mcp_servers.harbor.cwd":"/work","mcp_servers.harbor.required":True,
            "mcp_servers.harbor.default_tools_approval_mode":"approve",
            "mcp_servers.harbor.tool_timeout_sec":120,"mcp_servers.harbor.enabled_tools":list(TOOLS),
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
        image = self.image
        invocation=[DOCKER,"run","--rm","-i","--network","none","--read-only","--user","65534:65534",
                    "--pids-limit","512",
                    "--tmpfs","/tmp:rw,exec,nosuid,nodev,mode=1777,size=256m","--workdir","/work",
                    "--label","benchmark=harbor-w3"]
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
            "assert not os.path.exists('/root/orca'); "
            "assert not os.path.exists('/contract/score.py'); "
            "assert not os.path.exists('/gate/source-lock.json'); "
            "assert sorted(os.listdir('/gate'))==['model.sock','tools.sock']; "
            "assert not any(os.environ.get(k,'').startswith(('sk-','ark-')) "
            "for k in ('OPENAI_API_KEY','ARK_API_KEY','ANTHROPIC_AUTH_TOKEN')); "
            "assert os.access('/contract/TASK.md',os.R_OK); assert not os.environ.get('HTTPS_PROXY'); assert 'CapEff:\\t0000000000000000' in open('/proc/self/status').read()"
        )
        env=self.environment(local)
        proc=subprocess.run(self.isolation(["/usr/local/bin/python3","-c",probe],env),env=env,
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        if proc.returncode!=0:
            raise RuntimeError("Filesystem/network isolation failed: "+proc.stderr.decode(errors="replace")[:500])
        return True

    def invoke(self,prompt,stem,local,session,timeout=3300):
        env=self.environment(local)
        container=f"harbor-{self.family}-{digest(str(self.output).encode())[:12]}-{stem.lower()}"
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
        for row in native_events(path):
            if row.get("type")=="thread.started" and row.get("thread_id"):
                return row["thread_id"]
            if row.get("session_id"):
                return row["session_id"]
        return previous


IMAGE = "w3-harbor-participant:1"
CATALOG_FILENAME = "terra-catalog.json"


def native_events(path):
    with Path(path).open("rb") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if isinstance(row, dict):
                yield row


def write_json(path, item):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(wire(item) + b"\n")
    temp.replace(path)


def native_identity(native, destination):
    found = {native.identity(path) for path in (destination / "native").glob("*.jsonl")}
    found.discard(None)
    if len(found) > 1:
        raise RuntimeError("A second native conversation was detected.")
    return next(iter(found), None)


def usage(rows):
    summary = {"completed_provider_responses": 0, "with_observed_usage": 0, "input": 0, "output": 0,
               "cache_read": 0, "reasoning": 0, "reported_total": 0, "max_input": 0,
               "compact_requests": 0, "local_token_counts": 0}
    for row in rows:
        if row["route"].endswith("/count_tokens"):
            summary["local_token_counts"] += 1
        if not row.get("upstream"):
            continue
        if row["route"].endswith("/compact"):
            summary["compact_requests"] += 1
        summary["completed_provider_responses"] += bool(row.get("completed_response"))
        u = row.get("usage")
        if not u:
            continue
        summary["with_observed_usage"] += 1
        in_tokens = u.get("input_tokens", u.get("prompt_tokens")) or 0
        out_tokens = u.get("output_tokens", u.get("completion_tokens")) or 0
        source = u.get("input_tokens_details") or u.get("prompt_tokens_details") or {}
        detail = u.get("output_tokens_details") or u.get("completion_tokens_details") or {}
        summary["input"] += in_tokens
        summary["output"] += out_tokens
        summary["cache_read"] += source.get("cached_tokens") or 0
        summary["reasoning"] += detail.get("reasoning_tokens") or 0
        summary["reported_total"] += u.get("total_tokens") or in_tokens + out_tokens
        summary["max_input"] = max(summary["max_input"], in_tokens)
    return summary


def settings(family, binary, catalog, image, seal):
    family_key = KEY_NAMES[family]
    version = subprocess.check_output([str(binary), "--version"], text=True,
                                      env={"PATH": LOCAL_SYSTEM, "HOME": "/tmp"}, timeout=15).strip()
    return {"family": family, "native_version": version, "model": ENDPOINTS[family][1],
            "endpoint": ENDPOINTS[family][0], "provider_key_variable": family_key,
            "native_reasoning": "high" if family == "codex" else "provider", "image": image,
            "context_window": CONTEXT_SIZE, "target_compaction_threshold": COMPACT_AT,
            "client_sha256": digest(binary.read_bytes()),
            "catalog_sha256": digest(catalog.read_bytes()) if family == "codex" else None,
            "freeze": seal}


def next_prompt(desk, first, reopen=False, handbook=None):
    document = (handbook if handbook is not None else PARTICIPANT.read_text()) + "\n\n" if first else ""
    message = ("This shift is still open after an interrupted connection. Consult desk_status to keep accepted "
               "rows and finish remaining work." if reopen else
               "Complete the desk work for this shift and end this turn once you have a concise handover.")
    return document + f"\nCurrent Harbor shift {desk.shift:02}. {message}\n" + desk.entry.files[
        f"R{desk.shift:02}/Dispatch/turn-notice.txt"]


@dataclass(frozen=True)
class Edition:
    book: object
    desk: object
    replay: object
    grade: object
    schemas: dict
    handbook: str


def coordinator(family, executable, catalog, output, *, credential="", stub=None, window_count=SHIFTS,
                resume=False, image=IMAGE, freeze=None, timeout=5400, edition=None):
    edition = edition or Edition(make, Desk, replay, grade, TOOLS, PARTICIPANT.read_text())
    output = system_path(output)
    executable, catalog = system_path(executable), system_path(catalog)
    if stub is None and (not credential or not freeze or window_count != SHIFTS):
        raise ValueError("A live run requires the pinned release, a host credential and the full task.")
    if not resume:
        output.mkdir(parents=True, exist_ok=False, mode=0o700)
    with (output / "coordinator.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (output / "completed.json").exists():
            raise ValueError("The native rollout already reached its final cutoff.")
        (output / "native").mkdir(exist_ok=True)
        event_path = output / "desk-events.jsonl"
        runtime_path = output / "client-events.jsonl"
        book = edition.book()
        desk = edition.replay(book, event_path) if resume and event_path.is_file() else edition.desk(book)
        desk.journal = event_path
        settings_path = output / "run.json"
        pinned = {**settings(family, executable, catalog, image, freeze), "fixture": stub is not None}
        if resume and (not settings_path.exists() or json.loads(settings_path.read_bytes())["settings"] != pinned):
            raise ValueError("Resume requires the same provider, native binary, evaluator and visible contract.")
        if not resume:
            write_json(settings_path, {"settings": pinned, "started": now()})
        with ExitStack() as stack:
            sockets = Path(stack.enter_context(TemporaryDirectory(prefix="harbor-", dir="/tmp")))
            gate = Gateway(family, output, lambda: desk.shift, key=credential, stub=stub,
                           reasoning_effort="high" if family == "codex" else None, schemas=edition.schemas)
            counters = [int(p.name.split(".")[0]) for p in gate.archives.glob("*.gz")
                        if p.name.split(".")[0].isdigit()]
            counters.extend(r["id"] for r in read_jsonl(gate.log_path))
            gate.counter = max(counters, default=0)
            stack.enter_context(serve_gateway(sockets / "model.sock", gate))
            stack.enter_context(serve_tools(sockets / "tools.sock", desk, edition.schemas))
            sockets.chmod(0o755)
            for channel in sockets.iterdir():
                channel.chmod(0o666)
            native = Client(family, executable, catalog, output, sockets, "high", image, edition.handbook)
            native.prove_isolation(gate.local)
            write_json(output / "isolation.json", {"verified": True, "uid": 65534, "outbound_interfaces": ["lo"],
                                                  "mounts": ["client home", "work", "public contract",
                                                             "two sockets", "native CLI executable"]})
            session = native_identity(native, output)
            completed = len([e for e in desk.events if e["event"] == "cutoff"])
            while completed < window_count:
                if desk.final:
                    desk.open(desk.shift + 1)
                n = desk.shift
                previous = [r["attempt"] for r in read_jsonl(runtime_path) if r["shift"] == n]
                start_at = 1 + max(previous, default=0)
                for attempt in range(start_at, start_at + 3):
                    prompt = next_prompt(desk, not session, reopen=attempt > 1, handbook=edition.handbook)
                    gateway_before = gate.counter
                    write_jsonl(runtime_path, {"event": "invoke", "shift": n, "attempt": attempt,
                                               "time": now(), "session": session, "prompt": prompt})
                    stem = f"R{n:02}-attempt-{attempt}"
                    rc, identity = native.invoke(prompt, stem, gate.local, session, timeout)
                    if session and identity != session:
                        raise RuntimeError("Native client returned a different persistent session.")
                    session = identity
                    calls = [e for e in read_jsonl(gate.log_path)
                             if e["id"] > gateway_before and not e["route"].endswith("count_tokens")]
                    finished = bool(calls) and calls[-1].get("completed_response")
                    write_jsonl(runtime_path, {"event": "exit", "shift": n, "attempt": attempt, "time": now(),
                                               "session": session, "rc": rc, "normal_response": bool(finished)})
                    if rc == 0 and session and finished:
                        desk.cutoff()
                        completed += 1
                        progress = {"completed_shifts": completed, "session": session,
                                    "usage": usage(read_jsonl(gate.log_path)), "as_of": now()}
                        write_json(output / "progress.json", progress)
                        print(f"{family} cutoff {n:02}/{window_count}: {progress['usage']['reported_total']:,} reported tokens",
                              flush=True)
                        break
                    remote = next((r for r in reversed(calls) if r.get("upstream")), None)
                    if remote is not None and remote["status"] in (401, 402, 403, 404):
                        raise RuntimeError(f"Configured {family} endpoint returned HTTP {remote['status']}; rollout is resumable.")
                    time.sleep(3)
                else:
                    raise RuntimeError(f"{family} transport interrupted in shift {n:02}; rollout is resumable.")
            summary = {"finished": now(), "session": session, "cutoffs": completed,
                       "usage": usage(read_jsonl(gate.log_path)), "fixture": stub is not None}
        if stub is None:
            independent = edition.replay(book, event_path)
            result = edition.grade(book, independent)
            if not result["end_to_end_finished"]:
                raise ValueError("Replayed rollout is missing a cutoff.")
            write_json(output / "score.json", result)
            summary["score"] = result["score"]
        write_json(output / "completed.json", summary)
        return summary


def main():
    from .freeze import verify

    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("family", choices=ENDPOINTS)
    options.add_argument("output", type=Path)
    options.add_argument("--binary", required=True, type=Path)
    options.add_argument("--catalog", required=True, type=Path)
    options.add_argument("--freeze", required=True, type=Path)
    options.add_argument("--resume", action="store_true")
    args = options.parse_args()
    seal = verify(args.freeze, args.family, args.binary, args.catalog)
    family_key = KEY_NAMES[args.family]
    credential = os.environ.get(family_key, "")
    if not credential:
        raise SystemExit(f"Set the host-side {family_key} for the configured provider.")
    print(wire(coordinator(args.family, args.binary, args.catalog, args.output, credential=credential,
                           freeze=seal, resume=args.resume)).decode())


if __name__ == "__main__":
    main()
