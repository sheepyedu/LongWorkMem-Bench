"""Backfill revealable amendment sidecars only if both existing mission hashes are identical."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
from .calibrate import population
from .suites import instance


def materialize(raw,public,solver):
    manifest=json.loads((public/"freeze.json").read_text())
    for ns,s,i in population():
        if s!=4:continue
        leaf=Path(ns)/f"{s:02}"/f"{i:03}"
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);_,meta=instance(ns,s,i,folder,solver)
            prior=json.loads((public/leaf/"controls.json").read_text())
            for k in ("visible_sha256","physical_sha256"):
                if prior[k]!=meta[k]:raise RuntimeError("instance changed before publication")
            for name in ('previous.plan','amendment.json'):
                for root in (raw,public):shutil.copy2(folder/name,root/leaf/name)
                manifest[(leaf/name).as_posix()]=sha256((folder/name).read_bytes()).hexdigest()
    (public/"freeze.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    import sys
    materialize(*(Path(x).resolve() for x in sys.argv[1:]))
