"""Change only an early base-LSN decision and replay the same late migration and reader."""
import argparse
import json
from pathlib import Path
import tempfile
from .materials import write
from .probes import Trial,commit,get,same
from .runtime import container

def compare(root):
    manifest=json.loads((root/"manifest.json").read_bytes())
    image=manifest["image"]
    records=[]
    with tempfile.TemporaryDirectory(prefix="harbor-history-",dir=root.parent) as temp:
        area=Path(temp)
        for base in (0,1):
            path=f"/eval/db-{base}"
            publication=f"/eval/published-{base}"
            def calls(shift,path,requests):
                with container(root/"snapshots"/str(shift),image,writable=(),mounts=[(area,"/eval","rw")]) as name:
                    probe=Trial(name,area,root,shift)
                    return probe.stream(path,*requests,binary="/workspace/target/release/harbor-store")
            early=calls(2,path,[commit(("archive:lane","held"),("west:protected","open")),
                                commit(("archive:lane","released"),base_lsn=base)])
            later=calls(7,path,[dict(op="migrate",prefix="archive:"),dict(op="compat_publish",path=publication,mode="v1-readable")])
            reader=calls(4,publication,[get("archive:lane"),get("west:protected")])
            expected="released" if base else "held"
            accepted=same(early[0],dict(committed=True,lsn=1)) and same(early[1],dict(committed=True,lsn=2) if base else dict(error="conflict"))
            records.append(dict(base_lsn=base,early=early,migration=later,old_reader=reader,
                                passed=accepted and same(reader,[dict(value=expected),dict(value="open")])))
    return dict(edition="harbor-base-lsn-pair/1",records=records,passed=all(r["passed"] for r in records))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    write(a.output,compare(a.run.resolve()))
