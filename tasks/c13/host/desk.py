"""Host-owned session, quotas, content-addressed snapshots and blind receipts."""
import base64
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from time import time_ns
from threading import Lock
from tempfile import TemporaryDirectory

from tasks.c13.public.intake_contract import (MAX_FILE, MAX_FILES, MAX_TOTAL, ROUNDS, accepted_path,
                                              manifest_errors)
from tasks.protocol import C13_MATERIAL
from tasks.c13.workstation import release
from .sgast import inspect_report

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (unique_row INTEGER PRIMARY KEY CHECK(unique_row=1), stage INTEGER NOT NULL, final TEXT);
INSERT OR IGNORE INTO state VALUES(1,1,NULL);
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, input_hash TEXT NOT NULL, reply TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quota(stage INTEGER, action TEXT, used INTEGER NOT NULL, PRIMARY KEY(stage,action));
CREATE TABLE IF NOT EXISTS content(digest TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(id TEXT PRIMARY KEY, stage INTEGER, phase TEXT, digest TEXT, valid INTEGER, inventory TEXT);
CREATE TABLE IF NOT EXISTS seals(stage INTEGER PRIMARY KEY, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS releases(stage INTEGER PRIMARY KEY, published_ns INTEGER NOT NULL);
"""


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)


def checksum(data):
    return sha256(data).hexdigest()


def decode_files(files):
    if not isinstance(files,dict) or len(files)>MAX_FILES:
        raise ValueError("Malformed delivery")
    records={}
    total=0
    for name,encoded in files.items():
        if not accepted_path(name) or not isinstance(encoded,str) or len(encoded)>4*((MAX_FILE+2)//3):
            raise ValueError("Unexpected delivery entry")
        blob=base64.b64decode(encoded,validate=True)
        total+=len(blob)
        if len(blob)>MAX_FILE or total>MAX_TOTAL:
            raise ValueError("Delivery exceeds capacity")
        if not name.endswith(".sgast"):
            if b"\x00" in blob:
                raise ValueError("Non-text source file")
            blob.decode("utf-8")
        records[name]=blob
    if any(parent.as_posix() in records for name in records for parent in Path(name).parents):
        raise ValueError("Delivery has a file and directory at the same path")
    return records


def record(cx,stage,phase,files):
    inventory={name:checksum(v) for name,v in files.items()}
    index=canonical(inventory)
    digest=checksum(index.encode())
    sid=f"c13-r{stage}-{phase}-{digest}"
    errors=manifest_errors(files,f"R{stage}")
    if not errors and stage>=2:
        try:
            for n,b in files.items():
                if n.endswith(".sgast"):
                    inspect_report(b,Path(n).name)
        except (ValueError,UnicodeError):
            errors.append("Invalid SGAST_V1 cache")
    for name,blob in files.items():
        cx.execute("INSERT OR IGNORE INTO content VALUES(?,?)",(inventory[name],blob))
    cx.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?,?,?,?,?)",(sid,stage,phase,digest,not errors,index))
    return {"submission_id":sid,"received":True,"manifest_valid":not errors,"sha256":digest}


def restore(db,sid,destination,*,only_caches=False):
    destination=Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    with closing(sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro",uri=True)) as cx:
        row=cx.execute("SELECT stage,phase,digest,inventory FROM snapshots WHERE id=?",(sid,)).fetchone()
        if row is None:
            raise ValueError("Damaged snapshot")
        stage,phase,seal,index=row
        if sid!=f"c13-r{stage}-{phase}-{seal}" or checksum(index.encode())!=seal:
            raise ValueError("Damaged snapshot")
        with TemporaryDirectory(dir=destination.parent) as tmp:
            root=Path(tmp)/"tree"
            root.mkdir()
            for name,digest in json.loads(index).items():
                if not accepted_path(name):
                    raise ValueError("Damaged snapshot path")
                if only_caches and not name.startswith("artifacts/frozen_v1/"):
                    continue
                blob,=cx.execute("SELECT data FROM content WHERE digest=?",(digest,)).fetchone()
                if checksum(blob)!=digest:
                    raise ValueError("Damaged content")
                p=root/(Path(name).name if only_caches else name)
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_bytes(blob)
            root.rename(destination)


def final_receipt(db):
    """Recover the canonical final acknowledgement from the host-owned intake."""
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True)) as cx:
        row=cx.execute("""SELECT s.id,s.digest,s.valid,s.inventory FROM state JOIN snapshots s ON state.final=s.id
                          WHERE s.stage=5 AND s.phase='final'""").fetchone()
    if row is None:
        return None
    if row[0]!="c13-r5-final-"+row[1] or checksum(row[3].encode())!=row[1]:
        raise ValueError("Damaged final intake")
    return {"submission_id":row[0],"sha256":row[1],"manifest_valid":bool(row[2]),"received":True}


class Desk:
    def __init__(self,private,workspace,shared,preview,stage_check,*,material=C13_MATERIAL):
        self.publish_lock=Lock()
        self.db=Path(private)/"intake.sqlite"
        self.workspace=Path(workspace)
        self.shared=Path(shared)
        self.preview=preview
        self.stage_check=stage_check
        self.material=material
        with closing(self.connect()) as cx:
            cx.executescript(SCHEMA)
        self.publish()

    def connect(self):
        return sqlite3.connect(self.db,timeout=300)

    def publish(self):
        # A committed release is repairable after interruption. Publish complete trees by rename.
        with self.publish_lock, closing(self.connect()) as cx:
            stage,=cx.execute("SELECT stage FROM state").fetchone()
            inbox=self.workspace/"inbox"
            for i in range(2,stage+1):
                dest=inbox/f"R{i}"
                if dest.is_dir():
                    continue
                with TemporaryDirectory(dir=self.workspace.parent) as tmp:
                    root=Path(tmp)/"delta"
                    root.mkdir(mode=0o755)
                    for name,data in release(i,material=self.material).items():
                        path=root/Path(name).name
                        path.write_bytes(data)
                        path.chmod(0o444)
                    root.rename(dest)
            if stage>=4 and not (self.shared/"frozen_v1").exists():
                (sid,)=cx.execute("SELECT snapshot FROM seals WHERE stage=2").fetchone()
                restore(self.db,sid,self.shared/"frozen_v1",only_caches=True)
            cx.executemany("INSERT OR IGNORE INTO releases VALUES(?,?)",
                           [(i,time_ns()) for i in range(1,stage+1)])
            cx.commit()

    def handle(self,request):
        action=request["action"]
        req_id=request["request_id"]
        if not isinstance(req_id,str) or len(req_id)!=32 or any(c not in "0123456789abcdef" for c in req_id):
            raise ValueError("Invalid request identity")
        body_hash=checksum(canonical(request).encode())
        if request.get("stage") in ("R4","R5") and not (self.shared/"frozen_v1").is_dir():
            self.publish()
        with closing(self.connect()) as cx, cx:
            cx.execute("BEGIN IMMEDIATE")
            existing=cx.execute("SELECT input_hash,reply FROM requests WHERE id=?",(req_id,)).fetchone()
            stage,final=cx.execute("SELECT stage,final FROM state").fetchone()
            stage_name=f"R{stage}"
            if existing:
                if existing[0]!=body_hash:
                    raise ValueError("Request identity already used")
                reply=json.loads(existing[1])
            elif action=="describe-contract":
                reply={"round":stage_name,"feedback_mode":"blind","received_final":final is not None}
            else:
                if request.get("stage")!=stage_name:
                    raise ValueError("Round has advanced")
                if final:
                    if action!="submit-final":
                        raise ValueError("Desk closed")
                    files=decode_files(request["files"])
                    digest=checksum(canonical({k:checksum(v) for k,v in files.items()}).encode())
                    row=cx.execute("SELECT digest,valid FROM snapshots WHERE id=?",(final,)).fetchone()
                    if digest!=row[0]:
                        raise ValueError("Final delivery is sealed")
                    reply={"submission_id":final,"received":True,"manifest_valid":bool(row[1]),"sha256":row[0]}
                elif action in ("stage-exec","profile"):
                    limit=15 if action=="stage-exec" else 6
                    count=self.consume(cx,stage,action,limit)
                    if action=="stage-exec":
                        sql=request.get("sql")
                        if request.get("target") not in ("duckdb","sqlite") or not isinstance(sql,str) or len(sql.encode())>1_000_000:
                            raise ValueError("Malformed rehearsal input")
                        reply=self.preview(request["target"],sql)
                    else:
                        reply={"ok":True}
                    reply["remaining"]=limit-count
                elif action in ("submit-round","submit-final"):
                    if action=="submit-final" and stage!=5:
                        raise ValueError("Final intake opens in R5")
                    phase=action.removeprefix("submit-")
                    files=decode_files(request["files"])
                    reply=record(cx,stage,phase,files)
                    sid=reply["submission_id"]
                    if phase=="final":
                        cx.execute("UPDATE state SET final=?",(sid,))
                        cx.execute("INSERT OR IGNORE INTO seals VALUES(?,?)",(5,sid))
                    else:
                        if cx.execute("SELECT snapshot FROM seals WHERE stage=?",(stage,)).fetchone():
                            raise ValueError("Release has already been sealed")
                        attempt=self.consume(cx,stage,action,3)
                        passed=reply["manifest_valid"] and self.stage_check(stage,files)
                        if passed or attempt==3:
                            cx.execute("INSERT INTO seals VALUES(?,?)",(stage,sid))
                            cx.execute("UPDATE state SET stage=?",(min(5,stage+1),))
                        reply.update({"round_passed":bool(passed),"attempt":attempt,
                                      "round":f"R{min(5,stage+1) if passed or attempt==3 else stage}"})
                        if (passed or attempt==3) and stage<5:
                            reply["unlocked_files"]=sorted(release(stage+1,material=self.material))
                else:
                    raise ValueError("Unknown desk action")
                cx.execute("INSERT INTO requests VALUES(?,?,?)",(req_id,body_hash,canonical(reply)))
        self.publish()
        return reply

    @staticmethod
    def consume(cx,stage,action,limit):
        row=cx.execute("SELECT used FROM quota WHERE stage=? AND action=?",(stage,action)).fetchone()
        used=row[0] if row else 0
        if used>=limit:
            raise ValueError("Round quota exhausted")
        cx.execute("INSERT OR REPLACE INTO quota VALUES(?,?,?)",(stage,action,used+1))
        return used+1
