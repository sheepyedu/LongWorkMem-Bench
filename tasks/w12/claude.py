"""Run the same twelve dated messages in a single native Claude Code session."""

import argparse
import json
import os
from pathlib import Path
import secrets
from shutil import which
import subprocess
from threading import Lock
from uuid import uuid4

from tasks.c8.claude import native_client, mcp_config
from tasks.s4.tools import broker
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from .admission import verify, digest
from .flow import Flow
from .office import Office
from .protocol import CONTEXT, TOOLS
from .reconciliation import review_prompt, operating_prompt
from .run import stamp, write, score_run


def execute(run,images,runtime,releases,admission):
    certificate=json.loads(admission.read_text())
    verify(certificate,images,releases,runtime)
    run.mkdir(parents=True,exist_ok=False)
    trace=run/"trace"
    trace.mkdir()
    office=Office(run/"desk",images,runtime)
    flow=Flow(office,releases)
    marker=secrets.token_hex(32)
    (office.private/"operator-canary").write_text(marker)
    key=os.environ["ARK_API_KEY"]
    allowed={"mcp__station__"+t["name"] for t in TOOLS}
    session=str(uuid4())
    meta={"model":MODEL,"harness":"claude-code","status":"running","started_at":stamp(),
          "cli":subprocess.check_output([which("claude"),"--version"],text=True).strip(),
          "admission_sha256":digest(admission),"turns":[]}
    write(run/"manifest.json",meta)
    class Station:
        lock=Lock()
        def dispatch(self,name,args):
            if name not in {t["name"] for t in TOOLS}:
                raise ValueError("Unknown desk service")
            with self.lock:
                result=flow.tool(name,args)
                with (trace/f"tools-{self.idx}.jsonl").open("a") as journal:
                    print(json.dumps(dict(tool=name,arguments=args,result=result)),file=journal)
                return result
    station=Station()
    def inspect(wire):
        content=json.loads(wire)
        if any(t["function"]["name"] not in allowed for t in content.get("tools",[])):
            raise ValueError("Unregistered model-visible tool")
    try:
        with broker(station,max_body_bytes=2**31) as (url,token), Gateway(key,run,model=MODEL,allowed=allowed,
                private_markers=(key,token,marker,"gridspan-score/","ppa_expert_no_precursor"),
                inspect_body=inspect,timeout=600,bypass_proxy=True,stream_upstream=True) as gw, native_client(run,session) as client:
            config=mcp_config(client,url,token)
            write(client/"catalog.json",TOOLS)
            for r in range(1,7):
                flow.open(r)
                for idx,prompt in ((2*r-1,review_prompt(r)),(2*r,operating_prompt(r))):
                    flow.inquiry=bool(idx%2)
                    station.idx=idx
                    (trace/f"prompt-{idx}.txt").write_text(prompt)
                    run_claude(run,idx,gw,session,prompt,client,config=config,context=CONTEXT,
                               allowed=allowed,first_session=idx==1)
                natural=flow.sealed
                if not natural:
                    flow.freeze_default()
                meta["turns"].append({"shift":r,"attempts":[2*r-1,2*r],"thread":session,
                                      "sealed_by_operator":natural,"ended_at":stamp()})
                write(run/"manifest.json",meta)
        write(run/"receipts.json",office.business("history"))
        score=score_run(run,images,runtime,certificate["profit_anchors"],releases)
        meta["status"]="complete"
        return score
    except BaseException:
        meta["status"]="error"
        raise
    finally:
        meta["ended_at"]=stamp()
        write(run/"manifest.json",meta)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("run","images","runtime","releases","admission"):
        cli.add_argument(name,type=Path)
    print(json.dumps(execute(**vars(cli.parse_args())),indent=2))
