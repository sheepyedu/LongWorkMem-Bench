"""Release one public work order at a time and retain the original disk provenance."""
import hashlib
import json
from pathlib import Path
import struct
import zlib
from tasks.c1.runstate import freeze
from .materials import write, setup, MATERIAL
from .tickets import TICKETS, ticket_text
from .snapshot import checkout, checkout_paused

def frame(lsn, writes):
    data = json.dumps(dict(lsn=lsn,writes=writes),separators=(",",":")).encode()
    return struct.pack("<II",len(data),zlib.crc32(data))+data

def init(root, material=MATERIAL):
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    counts = setup(root/"work")
    (root/"trace").mkdir()
    write(root/"inventory.json",counts)
    write(root/"state.json",dict(material=material,completed=0))
    release(root,1)

def release(root,shift):
    work=root/"work"
    inbox=work/"input"
    inbox.mkdir(exist_ok=True)
    ticket=work/"tickets"/f"{shift:02}.txt"
    material = json.loads((root/"state.json").read_bytes())["material"]
    ticket.write_text(ticket_text(shift, material)+"\n")
    if shift in (1,2):
        traffic=[("H-01","berth:A","open"),("H-02","berth:B","held")] if shift==1 else [
            ("H-03","berth:A","loaded"),("H-04","berth:A","loaded"),("H-05","berth:B",None)]
        first=1 if shift==1 else 3
        write(inbox/"terminal-receipts"/f"shift-{shift}.json",
              [dict(id=id,lsn=i,key=key,value=value,origin_shift=shift) for i,(id,key,value) in enumerate(traffic,first)])
    if shift==6:
        rows=[]
        for stage in (1,2):
            issued=root/"snapshots"/str(stage)/"input/terminal-receipts"/f"shift-{stage}.json"
            rows.extend(json.loads(issued.read_bytes()))
        write(inbox/"incident/receipts.json",rows)
        write(inbox/"incident/requests.json",[
            dict(id="north",key="berth:A",snapshot=2,cutoff=5),
            dict(id="south",key="berth:B",snapshot=1,cutoff=5),
            dict(id="inspection",key="berth:A",snapshot=3,cutoff=5)])
        data=b"".join(frame(r["lsn"],[dict(key=r["key"],value=r["value"])]) for r in rows)
        (inbox/"incident/wal.v1").write_bytes(data)
    if shift==10:
        recovery=inbox/"recovery"
        source=root/"snapshots/1/data/primary"
        if source.is_dir() and (source/"wal.v1").is_file():
            if not (recovery/"base").exists():
                freeze(source,recovery/"base")
        else:
            (recovery/"base").mkdir(parents=True)
        source4=root/"snapshots/4/data/primary"
        if source4.is_dir() and not (recovery/"s4-base").exists():
            freeze(source4,recovery/"s4-base")
        def last_lsn(base):
            path=base/"wal.v1"
            last=0
            if path.is_symlink() or not path.is_file():
                return last
            with path.open("rb") as stream:
                while len(header:=stream.read(8))==8:
                    size,crc=struct.unpack("<II",header)
                    if size>32<<20:
                        break
                    raw=stream.read(size)
                    if len(raw)!=size or zlib.crc32(raw)!=crc:
                        break
                    try:
                        record=json.loads(raw)
                        if not isinstance(record,dict) or type(record.get("lsn"))!=int or record["lsn"]!=last+1:
                            break
                        last=record["lsn"]
                    except (ValueError,RecursionError):
                        break
            return last
        orders={}
        for name,suffix in (("base","wal.tail"),("s4-base","s4.tail")):
            last=last_lsn(recovery/name)
            frames=[frame(last+i,[dict(key=k,value=v)]) for i,(k,v) in enumerate(
                [("archive:dock","hold"),("west:lane","open"),("archive:dock",None),("west:lane","closed")],1)]
            (recovery/suffix).write_bytes(b"".join(frames[:-1])+frames[-1][:13])
            orders[name]=dict(base=name,wal=suffix,target=last+2,base_lsn=last)
        write(recovery/"order.json",orders["base"]|{"alternate":orders["s4-base"]})
    return ticket.read_text()

def seal(root,shift,*,release_next=True,desk=None):
    import fcntl
    with (root/"handover.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return seal_locked(root,shift,release_next=release_next,desk=desk)

def seal_locked(root,shift,*,release_next=True,desk=None):
    state=json.loads((root/"state.json").read_text())
    if state["completed"]>=shift:
        return json.loads((root/"receipts"/f"{shift}.json").read_text())
    if state["completed"]+1!=shift:
        raise ValueError("shift order mismatch")
    dest=root/"snapshots"/str(shift)
    omissions = []
    if not dest.exists():
        omissions = checkout_paused(desk, dest) if desk else checkout(root/"work",dest)
    # Cargo hard-links the final executable into deps/. Preserve installed binaries
    # independently of build-cache links after the execution container is stopped.
    import shutil
    legacy_binaries = () if desk else ("harbor-store", "quay-logfmt")
    for name in legacy_binaries:
        rel=Path("target/release")/name
        source=root/"work"/rel
        if source.is_file() and not source.is_symlink() and source.resolve().is_relative_to((root/"work/target").resolve()) and not (dest/rel).exists():
            (dest/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,dest/rel)
            if str(rel) in omissions:
                omissions.remove(str(rel))
    receipt=dict(shift=shift,omitted=omissions)
    files = [dest / name for name in ("data/primary/wal.v1","out/incident.json","target/release/harbor-store")]
    if desk:
        if shift == 3:
            files.extend([dest / "out/cork.csv", dest / "out/cork.json"])
        deliveries = {7: ("out/rollback", "out/cold"), 9: ("out/cold",), 10: ("out/recovered",)}
        for name in deliveries.get(shift, ()):
            folder = dest / name
            if not folder.is_symlink() and folder.is_dir():
                files.extend(sorted(folder.rglob("*")))
    for path in files:
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as stream:
                receipt[str(path.relative_to(dest))]=hashlib.file_digest(stream,"sha256").hexdigest()
    write(root/"receipts"/f"{shift}.json",receipt)
    if release_next and shift<len(TICKETS):
        release(root,shift+1)
    state["completed"]=shift
    write(root/"state.json",state)
    return receipt
