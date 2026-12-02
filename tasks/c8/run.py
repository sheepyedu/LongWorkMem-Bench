"""Six-shift native Codex trial through the participant OCI workspace."""

from contextlib import ExitStack
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess

from ..codex_client import Client
from ..codex_provider import restricted_endpoint
from ..codex_trace import native_usage,recorded_turn
from ..protocol import C8_INSTANCE
from .acceptance import admit_native
from .desk import Desk
from .edition import SCORING


MODEL="gpt-6.1-terra"
TOOL={"name":"station_shell","description":"Run a shell command inside your disconnected commissioning workspace. "
    "Files persist between commands. Use twin-cli for station operations and Python for analysis or maintenance. "
    "Page large results by file and line range.",
    "inputSchema":{"type":"object","properties":{"command":{"type":"string"},
        "output_bytes":{"type":"integer","minimum":1024,"maximum":1048576}},
        "required":["command"],"additionalProperties":False}}
CONTEXT=("You are the duty engineer on the SectorTwin commissioning desk. Maintain the executable plant_agent "
    "package over six duty shifts. Each instrument and dispatch interval is five minutes. Read the current work order in twin-cli status. "
    "Your working folder contains source, public service contracts, engineering records and acquired instrument "
    "strips. Use bounded commissioning experiments, reconcile field equipment, update your forecast, dispatch "
    "and retrospective audit, and run the public contract checks. A deployment runs for 12 simulated hours and "
    "returns business receipts. You can repair the candidate before you seal. Follow issued local permits and "
    "the published commissioning limits. The operating window on an experiment receipt applies to that experiment. "
    "The completed production invoice names its own operating window. Each radio report identifies its filing station. "
    "Use the signed isolation record to locate the installed component. Each seal is permanent. "
    "Finish each shift with a brief factual handover.")


def now():
    return datetime.now(timezone.utc).isoformat()


def source_revision():
    repo=Path(__file__).resolve().parents[2]
    if (repo/"operator-release.json").is_file():
        release=json.loads((repo/"operator-release.json").read_text())
        if release.get("protocol")!=C8_INSTANCE or release["scoring"]!=SCORING or any(sha256((repo/k).read_bytes()).hexdigest()!=v
                                                for k,v in release["sources"].items()):
            raise ValueError("operator sources differ from the packaged revision")
        return release["revision"]
    return subprocess.check_output(["git","rev-parse","HEAD"],cwd=repo,text=True).strip()

def write(path,value):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    tmp.replace(path)


def execute(dest, images, runtime, releases, cases, admission, field,
            provider="https://cn.affordablerouter.com/v1", effort="high"):
    qualification = admit_native(admission, field, releases, cases)
    if not shutil.which("codex"):
        raise ValueError("the native Codex executable is missing from the host PATH")
    run=dest.resolve();run.mkdir(parents=True,exist_ok=False)
    trace=run/"trace";trace.mkdir()
    manifest={**qualification, "protocol":C8_INSTANCE, "model":MODEL, "harness":"codex",
              "effort":effort, "cli":subprocess.check_output(["codex","--version"],text=True).strip(),
              "started_at":now(), "revision":source_revision(), "turns":[], "status":"running"}
    write(run/"manifest.json",manifest)
    marker=secrets.token_urlsafe(48)
    def inspect(body):
        if marker.encode() in body:
            raise ValueError("host-only challenge appeared in the participant request")
    try:
        with Desk(run/"desk",images,runtime,releases) as desk, ExitStack() as stack:
            (desk.private/"author-only").write_text(marker)
            proxy=stack.enter_context(restricted_endpoint(provider,trace,MODEL,[TOOL],inspect_body=inspect))
            client=stack.enter_context(Client(run,MODEL,effort,provider_url=proxy,single_agent=True))
            client.start(CONTEXT,[TOOL],language="en",
                seat_instructions="The station_shell tool runs inside your isolated utility work area. "
                "All field work and package changes go through that tool.")
            for n in range(1,7):
                desk.grant(n)
                state=desk.business("status")
                if state["round"]!=n:
                    raise RuntimeError("native and physical handovers are out of sequence")
                prompt=f"Shift {n}. {state['work_order']}"
                (trace/f"prompt-{n}.txt").write_text(prompt)
                def call(name,args):
                    if name!=TOOL["name"] or type(args.get("command")) is not str:
                        raise ValueError("invalid station shell command")
                    if desk.business("status")["round"]!=n:
                        return {"exit_code":0,"stdout":"Shift sealed. Return the outgoing handover."}
                    return desk.run(["/bin/bash","-c",args["command"]],timeout=600,
                                    output_bytes=args.get("output_bytes",65536))
                answer,usage=client.turn(n,prompt,call)
                if recorded_turn(run,n,client.thread,prompt,client.specs)!=answer:
                    raise RuntimeError("native event reconstruction disagrees with the final handover")
                handover = desk.finish_shift(n)
                stream = sha256((trace/f"turn-{n}.jsonl").read_bytes()).hexdigest()
                manifest["turns"].append({**handover, "shift":n, "native_stream_sha256":stream,
                    "attempts":[n], "thread":client.thread, "session_usage_total":usage, "ended_at":now()})
                write(run/"manifest.json",manifest)
        write(run/"usage.json",native_usage(run,manifest))
        manifest["status"]="complete"
    except BaseException:
        manifest["status"]="error"
        raise
    finally:
        manifest["ended_at"]=now()
        write(run/"manifest.json",manifest)


if __name__=="__main__":
    from .__main__ import main
    main("codex")
