"""Blind six-shift SectorTwin experiment using native Claude Code and DeepSeek Flash."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..s4.tools import broker
from ..w1.claude import run_claude
from ..w1.gateway import Gateway, MODEL
from ..protocol import C8_INSTANCE
from .acceptance import admit_native
from .desk import Desk
from .run import CONTEXT, TOOL, now, source_revision, write


ALLOWED={"mcp__station__station_shell"}
WINDOW=180000


@contextmanager
def native_client(location,session):
    with TemporaryDirectory(prefix="sector-station-") as tmp:
        client=Path(tmp)
        (client/"desk").mkdir()
        try:
            yield client
        finally:
            native=location/"native"
            native.mkdir(exist_ok=True)
            for log in (client/"config/projects").glob(f"*/{session}.jsonl"):
                if log.is_file() and not log.is_symlink():
                    shutil.copy2(log,native/log.name)
                    attachments=log.with_suffix("")/"tool-results"
                    if attachments.is_dir():
                        shutil.copytree(attachments,native/"tool-results")


def boundary(wire):
    body=json.loads(wire)
    names=[t["function"]["name"] for t in body.get("tools",[])]
    if body.get("model")!=MODEL or any(n not in ALLOWED for n in names):
        raise ValueError("the request differs from the native station contract")
    for marker in (b"sectortwin-score/",b"sectortwin-field/",b"cases_detail",b"oracle-hindsight",
                   b"/sim-private/",b"judge.hindsight_grade",b'"utility_anchors"'):
        if marker in wire:
            raise ValueError("private evaluation material in outgoing provider request")


class Station:
    def __init__(self,desk,trace):
        self.desk=desk
        self.trace=trace
        self.shift=0

    def dispatch(self,name,args):
        if (name!="station_shell" or not isinstance(args,dict) or set(args)-{"command","output_bytes"}
                or not isinstance(args.get("command"),str)):
            raise ValueError("unknown station call")
        if self.desk.business("status")["round"]!=self.shift:
            result={"exit_code":0,"stdout":"Shift sealed. Return the outgoing handover."}
        else:
            result=self.desk.run(["/bin/bash","-c",args["command"]],output_bytes=args.get("output_bytes",65536))
        entry={"command":args,"result":result}
        with (self.trace/f"tools-{self.shift}.jsonl").open("a") as stream:
            stream.write(json.dumps(entry,ensure_ascii=False)+"\n")
        return result


def mcp_config(client,url,token):
    entry=client/"station_mcp.py"
    shutil.copy2(Path(__file__).with_name("cc_mcp.py"),entry)
    catalog=client/"catalog.json"
    write(catalog,[TOOL])
    return {"mcpServers":{"station":{"command":sys.executable,"args":[str(entry),url,token,str(catalog)]}}}


def execute(dest, images, runtime, releases, cases, admission, field):
    qualification = admit_native(admission, field, releases, cases)
    key=os.environ["ARK_API_KEY"]
    dest=dest.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    trace=dest/"trace"
    trace.mkdir()
    manifest={**qualification, "protocol":C8_INSTANCE, "model":MODEL, "harness":"claude-code",
              "cli":subprocess.check_output(["claude","--version"],text=True).strip(),
              "started_at":now(), "revision":source_revision(), "native_compact_window":WINDOW,
              "status":"running", "turns":[]}
    write(dest/"manifest.json",manifest)
    marker=secrets.token_urlsafe(48)
    try:
        with Desk(dest/"desk",images,runtime,releases) as desk:
            station=Station(desk,trace)
            (desk.private/"operator-challenge").write_text(marker)
            session=str(uuid4())
            location=dest/"sessions"/session
            location.mkdir(parents=True)
            with broker(station) as (url,token), Gateway(key,dest,allowed=ALLOWED,model=MODEL,
                    private_markers=(key,token,marker),inspect_body=boundary,timeout=600,bypass_proxy=True,
                    direct_response=True) as gateway, native_client(location,session) as client:
                config=mcp_config(client,url,token)
                for shift in range(1,7):
                    desk.grant(shift)
                    station.shift=shift
                    state=desk.business("status")
                    if state["round"]!=shift:
                        raise ValueError("physical and model shifts differ")
                    prompt=f"Shift {shift}. {state['work_order']}"
                    (trace/f"prompt-{shift}.txt").write_text(prompt)
                    count=run_claude(dest,shift,gateway,session,prompt,client,config=config,
                         context=CONTEXT+" Use the station_shell tool for all field work and file access.",
                         allowed=ALLOWED,first_session=shift==1,compact_window=WINDOW)
                    handover = desk.finish_shift(shift)
                    stream = sha256((trace/f"turn-{shift}.jsonl").read_bytes()).hexdigest()
                    manifest["turns"].append({**handover, "shift":shift, "native_stream_sha256":stream,
                        "session":session, "provider_calls":count, "ended_at":now()})
                    write(dest/"manifest.json",manifest)
        manifest["status"]="complete"
    except BaseException:
        manifest["status"]="error"
        raise
    finally:
        manifest["ended_at"]=now()
        write(dest/"manifest.json",manifest)


if __name__=="__main__":
    from .__main__ import main
    main("claude-code")
