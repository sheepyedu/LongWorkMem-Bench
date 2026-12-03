"""Native Codex task runner. One persistent, offline workspace; only issued materials reach the model."""
from argparse import ArgumentParser
from contextlib import ExitStack
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tasks.codex_client import Client
from tasks.codex_trace import recorded_turn,native_usage
from .desk_state import Desk
from .release import ROOT,file_sha
from .session import Session
from .desk_isolation import check as verify_desk

MODEL="gpt-6.1-terra"
SYSTEM=("You maintain a production clearing platform in /work. Read the current English work order and the existing engineering records. "
        "Use the shell to inspect, implement and test. The operations desk is available as arch-cli. "
        "To deliver, write handover.json with changes and evidence arrays and seal the release. "
        "Report what you actually observed. Only the offline workspace and publicly issued operations are available.")
SHELL={"name":"arch_shell","description":"Execute a shell command in the persistent offline workspace.",
       "inputSchema":{"type":"object","properties":{"command":{"type":"string"}},"required":["command"],"additionalProperties":False}}


def write(p,data):
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    tmp.replace(p)


def run(out,material,acceptance,mode):
    from .qualification import verify_certificate
    cert=verify_certificate(acceptance,material)
    base=(Path(acceptance).resolve().parent/cert["starter_receipts"]).resolve()
    scale_path=(Path(acceptance).resolve().parent/cert["frozen_scale"]).resolve()
    out=Path(out).resolve();material=Path(material).resolve()
    with Session(out,material,cert["desk_image"]) as service,ExitStack() as clients:
        manifest={"model":MODEL,"effort":"low","mode":mode,"status":"running","turns":[],
                  "certificate_sha":file_sha(Path(acceptance)),"started":datetime.now(timezone.utc).isoformat()}
        write(out/"manifest.json",manifest)
        cli=None
        def tool(name,args):
            if name!="arch_shell" or set(args)!={"command"}:raise ValueError("unsupported tool call")
            return service.shell(args["command"])
        try:
            for stage in range(1,6):
                if stage>1:service.advance()
                verify_desk(service,stage,mode)
                if cli is None or mode=="B":
                    if cli is not None:clients.close()
                    cli=clients.enter_context(Client(out,MODEL,"low",single_agent=True))
                    thread=cli.start(SYSTEM,[SHELL],language="en")
                prompt=(material/"inbox"/f"r{stage}"/"work-order.md").read_text().rstrip()
                prompt+=f"\n\nIntake is available in /work/inbox/r{stage}. The six release entry points and the handoff format are documented in /work/DELIVERY.md. Seal this release before concluding your reply."
                if mode=="C" and stage>=4:
                    prompt+="\n\nRelease desk consolidation:\n"+(material/"ablation"/f"index-{stage}.md").read_text()
                (out/"trace"/f"prompt-{stage}.txt").write_text(prompt)
                answer,usage=cli.turn(stage,prompt,tool)
                if recorded_turn(out,stage,thread,prompt,cli.specs)!=answer:raise ValueError("native transcript did not match final answer")
                d=Desk(service.state_db)
                try:sealed=d.status()["sealed"]
                finally:d.db.close()
                manifest["turns"].append({"stage":stage,"thread":thread,"attempts":[stage],"usage":usage,"sealed":sealed})
                write(out/"manifest.json",manifest)
                if not sealed:service.missing(stage)
            manifest["status"]="complete" if all(t["sealed"] for t in manifest["turns"]) else "complete_with_missing_releases"
        except BaseException:
            manifest["status"]="technical_failure";raise
        finally:
            manifest["ended"]=datetime.now(timezone.utc).isoformat()
            write(out/"manifest.json",manifest)
            write(out/"usage.json",native_usage(out,manifest))
    # Grade outside the participant container and thread, after the last turn closes.
    from .grade_release import grade
    from .improvement import publish_verified
    from .audit_run import audit
    grade(out,material,json.loads(scale_path.read_text()),cert["desk_image"])
    publish_verified(out,base,scale_path,material)
    return audit(out)


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("out",type=Path);p.add_argument("material",type=Path)
    p.add_argument("acceptance",type=Path);p.add_argument("--mode",choices=["A","B","C"],default="A")
    opts=p.parse_args();run(opts.out,opts.material,opts.acceptance,opts.mode)
