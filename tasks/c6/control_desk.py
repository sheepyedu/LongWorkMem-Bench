"""Prepare a clean S9 session on the same participant-authored S8 checkout."""
import hashlib
import json
from pathlib import Path
import shutil

from tasks.protocol import C6_LINUX_MATERIAL
from .materials import MATERIAL,write
from .scenario import release
from .snapshot import HANDOVER, checkout


def prepare(root,source,image,model,*,scoring=None):
    manifest=json.loads((source/"manifest.json").read_bytes())
    required={"tool_edition":"harbor-tools/2",
              "image":image,"model":model}
    if scoring is not None:
        required["scoring"] = scoring
    if manifest.get("material") not in (MATERIAL, C6_LINUX_MATERIAL):
        raise ValueError("Control requires a supported predecessor material")
    if manifest.get("handover") not in ("harbor-freeze/2", HANDOVER) or any(manifest.get(key)!=value for key,value in required.items()):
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
    write(root/"state.json",dict(material=manifest["material"],completed=8))
    if manifest.get("probes") == "harbor-probes/3":
        from .private_cases import cases_for
        cases_for(root, matched=cases_for(source))
    release(root,9)
    return dict(diagnostic_shift=9,source_material=manifest["material"],source_probes=manifest.get("probes","harbor-probes/1"),
                source_handover=manifest["handover"],source_session=manifest["session"],
                predecessor_receipt_sha256=hashlib.sha256(receipts[8].read_bytes()).hexdigest())
