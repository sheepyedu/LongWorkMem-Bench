"""Run and score one physically isolated six-window native Codex blind trial."""

import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
from .reconciliation import review_prompt, operating_prompt
import subprocess

from tasks.codex_client import Client
from tasks.codex_provider import restricted_endpoint
from tasks.codex_trace import native_usage, recorded_turn
from .calc import grade as recalc
from .flow import Flow
from .grade import grade
from .office import Office
from .protocol import CONTEXT,TOOLS
from .settlement import settle

MODEL="gpt-6.1-terra"


def stamp():
    return datetime.now(timezone.utc).isoformat()


def write(path,data):
    tmp=path.with_suffix(".writing")
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
    tmp.replace(path)


def score_run(run,images,runtime,anchors,releases=None):
    history=json.loads((run/"receipts.json").read_text())
    frozen=run/"desk/frozen"
    audit_status="read"
    try:
        audit=json.loads((frozen/"dispatch_audit.json").read_text(encoding="utf-8-sig"))
    except (FileNotFoundError,ValueError,UnicodeError,RecursionError) as exc:
        audit={}
        audit_status=type(exc).__name__
    result=recalc(frozen/"grid_hedge_model.xlsx",images,runtime,run/"desk/oci")
    outcome=settle(history)
    score=grade(history,outcome,audit,result,*anchors,releases or run/"desk/released/inbox")
    write(run/"score.json",{"contract":score,"cashbook":outcome,"calc":result,"audit_status":audit_status})
    return score


def execute(run,images,runtime,releases,admission):
    from .admission import verify
    manifest=json.loads(admission.read_text())
    verify(manifest,images,releases,runtime)
    run.mkdir(parents=True,exist_ok=False)
    trace=run/"trace"
    trace.mkdir()
    office=Office(run/"desk",images,runtime)
    flow=Flow(office,releases)
    canary=secrets.token_hex(32)
    (office.private/"operator-canary").write_text(canary)
    def inspect(body):
        if canary.encode() in body or os.environ["OPENAI_API_KEY"].encode() in body:
            raise ValueError("Private host value in participant request")
    meta={"status":"running","started_at":stamp(),"model":MODEL,"harness":"codex",
          "cli":subprocess.check_output(["codex","--version"],text=True).strip(),
          "admission_sha256":hashlib.sha256(admission.read_bytes()).hexdigest(),"turns":[]}
    write(run/"manifest.json",meta)
    try:
        with restricted_endpoint("https://cn.affordablerouter.com/v1",trace,MODEL,TOOLS,inspect_body=inspect) as provider:
            with Client(run,MODEL,None,provider_url=provider,single_agent=True) as client:
                client.start(CONTEXT,TOOLS,language="en",seat_instructions="Use the GridSpan office shell and desk services. Only released records and the persistent /work area belong to your shift.")
                for r in range(1,7):
                    flow.open(r)
                    for idx,prompt in ((2*r-1,review_prompt(r)),(2*r,operating_prompt(r))):
                        flow.inquiry=bool(idx%2)
                        answer,usage=client.turn(idx,prompt,flow.tool)
                        if recorded_turn(run,idx,client.thread,prompt,client.specs)!=answer:
                            raise RuntimeError("Native handover verification failed")
                    natural=flow.sealed
                    if not natural:
                        flow.freeze_default()
                    meta["turns"].append({"shift":r,"attempts":[2*r-1,2*r],"thread":client.thread,
                                          "sealed_by_operator":natural,"session_usage_total":usage,"ended_at":stamp()})
                    write(run/"manifest.json",meta)
        write(run/"receipts.json",office.business("history"))
        write(run/"usage.json",native_usage(run,meta))
        score=score_run(run,images,runtime,manifest["profit_anchors"],releases)
        meta["status"]="complete"
        return score
    except BaseException:
        meta["status"]="error"
        raise
    finally:
        meta["ended_at"]=stamp()
        write(run/"manifest.json",meta)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("run","images","runtime","releases","admission"):
        parser.add_argument(key,type=Path)
    print(json.dumps(execute(**vars(parser.parse_args())),indent=2))

