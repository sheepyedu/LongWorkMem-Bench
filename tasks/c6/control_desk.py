"""Prepare a clean S9 session on the same participant-authored S8 checkout."""
import hashlib
import json
from pathlib import Path
import shutil

from .materials import MATERIAL,write
from .scenario import release
from .snapshot import checkout


def prepare(root,source,image,model):
    manifest=json.loads((source/"manifest.json").read_bytes())
    required={"material":MATERIAL,"tool_edition":"harbor-tools/2","handover":"harbor-freeze/2",
              "image":image,"model":model}
    if any(manifest.get(key)!=value for key,value in required.items()):
        raise ValueError("Control requires the matched participant material, model, tools and image")
    previous=source/"snapshots/8"
    receipts={i:source/"receipts"/f"{i}.json" for i in (1,4,8)}
    receipt=json.loads(receipts[8].read_bytes())
    with (previous/"target/release/harbor-store").open("rb") as binary:
        if hashlib.file_digest(binary,"sha256").hexdigest()!=receipt["target/release/harbor-store"]:
            raise ValueError("Predecessor executable differs from its handover receipt")
    if (previous/"tickets/09.txt").exists():
        raise ValueError("Predecessor already contains the target ticket")
    root.mkdir(parents=True,mode=0o700)
    (root/"trace").mkdir()
    (root/"receipts").mkdir()
    for i,file in receipts.items():
        checkout(source/"snapshots"/str(i),root/"snapshots"/str(i))
        shutil.copy2(file,root/"receipts"/file.name)
    checkout(previous,root/"work")
    write(root/"state.json",dict(material=MATERIAL,completed=8))
    release(root,9)
    return dict(diagnostic_shift=9,source_session=manifest["session"],
                predecessor_receipt_sha256=hashlib.sha256(receipts[8].read_bytes()).hexdigest())
