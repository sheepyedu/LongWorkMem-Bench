"""Submit the actual staged reference through the blind participant socket under OCI."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import time

from .egress_oci_check import audited_proxy
from .fixture_audit import snapshot,compare
from .intake_server import Server
from .native_rollout import running,service,writable,fixtures,inventory
from .oci import ROLE_UID,config
from .proxy_bridge import with_agent_relay
from .releases import ROUNDS
from ..workstation import assemble


def run(runtime,agent,mitmdump,staged,output):
    expected=json.loads((staged/"receipts.json").read_bytes())
    output.mkdir(mode=0o700,parents=True,exist_ok=False)
    received={}
    with TemporaryDirectory(prefix="c12-ref-seat-") as tmp,ExitStack() as stack:
        b=Path(tmp)
        b.chmod(0o711)
        public=b/"public"
        public.mkdir()
        db=output/"intake.db";released=b/"released"
        stack.enter_context(service(Server(db,public,released)))
        fixtures(released)
        stack.enter_context(audited_proxy(agent,mitmdump,output/"egress",public))
        owner=ROLE_UID["agent"]
        dirs={name:writable(b/name,owner) for name in ("submission","build","scratch")}
        mounts={"/workspace":released,"/run/symcore":public,
                "/workspace/final_receipt.json":writable(b/"receipt",owner,directory=False),
                **{"/workspace/"+name:path for name,path in dirs.items()}}
        cfg=config("agent",agent,with_agent_relay(["/bin/sleep","infinity"]),mounts,address_limit=8<<30)
        proc,cli=stack.enter_context(running(runtime,b,cfg,output/"agent.log"))
        for _ in range(100):
            if proc.poll() is not None:raise RuntimeError("Reference seat stopped")
            try:
                before=inventory(cli);break
            except subprocess.CalledProcessError:time.sleep(.1)
        else:raise RuntimeError("Reference seat unavailable")
        for stage in ROUNDS:
            submission=dirs["submission"]
            for p in submission.iterdir():
                if p.is_dir():shutil.rmtree(p)
                else:p.unlink()
            shutil.copytree(staged/stage,submission,dirs_exist_ok=True)
            for p in submission.rglob("*"):os.chown(p,owner,owner)
            args=["submit-final"] if stage=="R5" else ["submit-round","--round",stage]
            receipt=json.loads(subprocess.check_output([*cli,"sym-cli",*args],timeout=120))
            if not receipt["received"] or not receipt["manifest_valid"] or receipt["submission_id"]!=expected[stage]["submission_id"]:
                raise ValueError(f"Reference bytes changed at {stage}")
            received[stage]=receipt
        (output/"inventory.json").write_text(json.dumps({"before":before,"after":inventory(cli)}))
        clean=b/"expected"
        assemble(clean,"R5");fixtures(clean)
        old,new=snapshot(clean),snapshot(released)
        if compare(old,new):raise ValueError("Public material changed")
        for name,value in (("before",old),("after",new)):
            (output/"egress"/f"fixtures-{name}.json").write_text(json.dumps(value))
    (output/"receipts.json").write_text(json.dumps(received,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for k in ("agent","mitmdump","staged","output"):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
