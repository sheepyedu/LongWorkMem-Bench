"""Isolate a final verification request's units error from an already frozen policy."""

import argparse
import base64
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3

from .desk import Desk
from .host.ledger import Ledger
from .host.protocol import validate_release


def run(source,**settings):
    source_db=source/"sim-private/audit.sqlite"
    source_tip=Ledger(source_db,None,None).verify()
    with closing(sqlite3.connect(source_db)) as db:
        records=[json.loads(r[0]) for r in db.execute("SELECT request_body FROM receipts ORDER BY seq")]
    def install(desk,files):
        package=desk.workspace/"plant_agent"
        shutil.rmtree(package)
        package.mkdir()
        for name,data in files.items():
            target=package/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(base64.b64decode(data,validate=True))
    with Desk(**settings) as desk:
        final_abort=False
        for turn in range(1,7):
            desk.grant(turn)
            for req in (r for r in records if r["round"]==turn):
                op=req["op"]
                if op=="probe" and turn==6 and final_abort:
                    continue
                install(desk,req["release"])
                if op=="probe":
                    plan=req["plan"]
                    if turn==6:
                        plan={"window_id":"night","steps":1,"controls":{"pump":0.681}}
                        final_abort=True
                    (desk.workspace/"verification.json").write_text(json.dumps(plan))
                    result=desk.business("probe","--zone",req["zone"],"--plan","verification.json","--out","receipt.json")
                    if result["receipt"]["debit"]!=(2 if turn==6 else 1):
                        raise ValueError("incorrect verification debit")
                else:
                    result=desk.business(op,"--release","plant_agent")
                    if result["package_sha"]!=validate_release(req["release"]):
                        raise ValueError("receipt fault changed the candidate")
        tip=Ledger(desk.private/"audit.sqlite",None,None).verify()
        (desk.root/"control.json").write_text(json.dumps({"kind":"probe-unit-fault","source_tip":source_tip,
                                                          "tip":tip},indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("source","root","runtime","images","releases"):
        p.add_argument("--"+k,type=Path,required=True)
    run(**vars(p.parse_args()))
