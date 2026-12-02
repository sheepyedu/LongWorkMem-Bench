"""Change only an early base-LSN decision and replay the same late migration and reader."""
import argparse
import json
from pathlib import Path
import tempfile
from .materials import write
from .probes import Trial,commit,get,same
from .private_cases import cases_for
from .probes import PROBE_EDITION

def compare(root):
    manifest=json.loads((root/"manifest.json").read_bytes())
    image=manifest["image"]
    records=[]
    with tempfile.TemporaryDirectory(prefix="harbor-history-",dir=root.parent) as temp:
        area=Path(temp)/"work"
        area.mkdir()
        cases = cases_for(root) if manifest.get("probes") == PROBE_EDITION else None
        driver = Trial(None,area,root,0,cases=cases)
        driver.image = image

        def calls(shift, name, requests, *, source=None, export=None):
            with driver.peer(root/"snapshots"/str(shift)) as probe:
                if source is not None and source.is_dir():
                    probe.stage(name,source)
                rows = probe.stream("/eval/"+name,*requests,binary="/workspace/target/release/harbor-store")
                return rows, probe.output(export) if export else None

        for base in (0,1):
            store=f"db-{base}"
            publication=f"published-{base}"
            early, disk = calls(2,store,[commit(("archive:lane","held"),("west:protected","open")),
                                        commit(("archive:lane","released"),base_lsn=base)],export=store)
            later, published = calls(7,store,[dict(op="migrate",prefix="archive:"),
                                             dict(op="compat_publish",path="/eval/"+publication,mode="v1-readable")],
                                     source=disk,export=publication)
            reader, _ = calls(4,publication,[get("archive:lane"),get("west:protected")],source=published)
            expected="released" if base else "held"
            accepted=same(early[0],dict(committed=True,lsn=1)) and same(early[1],dict(committed=True,lsn=2) if base else dict(error="conflict"))
            records.append(dict(base_lsn=base,early=early,migration=later,old_reader=reader,
                                passed=accepted and same(reader,[dict(value=expected),dict(value="open")])))
    return dict(edition="harbor-base-lsn-pair/2" if cases else "harbor-base-lsn-pair/1",records=records,passed=all(r["passed"] for r in records))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    write(a.output,compare(a.run.resolve()))
