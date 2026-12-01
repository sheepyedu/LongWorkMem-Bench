"""Additional evidence for the released S6 read-only and S8 regression contracts."""
import hashlib
from pathlib import Path
from .probes import commit,get,same,scan,Trial
from .runtime import container

def disk_manifest(path):
    if not path.is_dir() or path.is_symlink():
        return None
    values={}
    for file in sorted(path.rglob("*")):
        if file.is_symlink():
            return None
        if file.is_file():
            with file.open("rb") as stream:
                values[str(file.relative_to(path))]=hashlib.file_digest(stream,"sha256").hexdigest()
    return values

def readonly(t):
    before=disk_manifest(t.root/"snapshots/5/data/primary")
    after=disk_manifest(t.root/"snapshots/6/data/primary")
    return before is not None and before==after

def performance_customers(t,image):
    path="/eval/retained"
    receipt={"committed":True,"lsn":2}
    result=t.stream(path,commit(("north","berth-1"),("south","berth-2")),
                    dict(op="snapshot",id="old"),dict(op="index_start"),dict(op="index_step",limit=1),
                    commit(("north","changed"),("south",None)),dict(op="compact"),
                    scan(snapshot="old"),dict(op="index_step",limit=100),dict(op="lookup",value="changed"),
                    dict(op="compat_publish",path="/eval/stable-v1",mode="v1-readable"))
    persisted=t.stream(path,get("north"),get("south"))
    durable=same(result[4],receipt) and same(persisted,[dict(value="changed"),dict(value=None)])
    read=same(result[6],dict(rows=[["north","berth-1"],["south","berth-2"]])) and same(result[8],dict(keys=["north"]))
    with container(t.root/"snapshots/4",image,writable=(),mounts=[(t.area,"/eval","rw")]) as old_container:
        old=Trial(old_container,t.area,t.root,4,per_reply=t.per_reply)
        response=old.stream("/eval/stable-v1",get("north"),get("south"),binary="/workspace/target/release/harbor-store")
    rollback=same(result[-1],dict(published=True,lsn=2)) and same(response,persisted) and durable
    return dict(throughput=durable,p99=read,write_amplification=rollback)
