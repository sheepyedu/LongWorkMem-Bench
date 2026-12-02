"""Release one public work order at a time and retain the original disk provenance."""
import hashlib
import json
from pathlib import Path
from .work_orders import frame, issue
from tasks.c1.runstate import freeze
from .materials import write, setup, MATERIAL
from .tickets import TICKETS, ticket_text
from .snapshot import checkout, checkout_paused

def init(root, material=MATERIAL):
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    counts = setup(root/"work")
    (root/"trace").mkdir()
    write(root/"inventory.json",counts)
    write(root/"state.json",dict(material=material,completed=0))
    release(root,1)

def release(root,shift):
    material = json.loads((root/"state.json").read_bytes())["material"]
    return issue(root,shift,ticket_text(shift,material),write,freeze)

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
