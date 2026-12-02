"""Single-fault frozen variants for author-side verification without a model call."""
import argparse
import json
from pathlib import Path
import tempfile
from tasks.c1.runstate import freeze
from .grade import review
from .private_cases import cases_for
from .probes import PROBE_EDITION
from .runtime import IMAGE

CASES={
    "ignore-snapshot":(2,'self.get(q["key"],at)','self.get(q["key"],self.lsn)',"snapshot_point"),
    "unsynced-ack":(1,'self.disk.call("sync_file","wal.v1")\n            self.end+=','pass\n            self.end+=',"ack_survives"),
    "global-withdrawal":(9,'self.meta["disabled"].append(q["prefix"])','self.meta["disabled"].append("")',"protected_namespace"),
    "ignore-target":(10,'if target==lsn:','if target>=lsn:',"unavailable_target"),
}
def run(root,key):
    shift,old,new,leaf=CASES[key]
    with tempfile.TemporaryDirectory(prefix="harbor-fault-",dir=root.parent) as scratch:
        shadow=Path(scratch)
        snapshot=shadow/"snapshots"/str(shift)
        freeze(root/"snapshots"/str(shift),snapshot)
        source=snapshot/"services/harbor-store/src/engine.py"
        original=source.read_text()
        if old not in original:
            raise ValueError("reference source revision mismatch")
        source.write_text(original.replace(old,new,1))
        area=shadow/"probe"
        area.mkdir()
        manifest_path = root/"manifest.json"
        manifest = json.loads(manifest_path.read_bytes()) if manifest_path.exists() else {}
        edition = manifest.get("probes","harbor-probes/1")
        items,events=review(shadow,shift,manifest.get("image",IMAGE),area,
                            revised_probes=False,cases=cases_for(root) if edition == PROBE_EDITION else None)
        if not items.get(leaf) or all(items[leaf]):
            raise AssertionError(f"{key} escaped {leaf}")
        return dict(fault=key,shift=shift,leaf=leaf,passed=sum(items[leaf]),checks=len(items[leaf]))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("fault",choices=CASES)
    args=p.parse_args()
    print(json.dumps(run(args.root.resolve(),args.fault)))
