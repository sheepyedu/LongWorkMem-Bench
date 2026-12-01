"""Independent author implementation with WAL, disk-backed MVCC and a rebuildable value index."""
import argparse
import base64
import json
import os
from pathlib import Path
import socket
import sqlite3
from contextlib import closing
import struct
import sys
import tempfile
import zlib

class Storage:
    def __init__(self,root):
        self.root=root
        self.socket=os.getenv("HARBOR_DEVICE")
        if not self.socket:
            root.mkdir(parents=True,exist_ok=True)
    def call(self,op,*args):
        if self.socket:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(self.socket)
                s.sendall(json.dumps(dict(op=op,args=args)).encode()+b"\n")
                reply=json.loads(s.makefile("rb").readline())
            if "error" in reply:
                raise OSError(reply["error"])
            return reply["result"]
        if op=="list":
            return os.listdir(self.root)
        if op=="sync_directory":
            fd=os.open(self.root,os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            return
        name,*rest=args
        p=self.root/name
        if op=="create":
            p.touch(exist_ok=False)
        elif op=="truncate":
            os.truncate(p,rest[0])
        elif op=="sync_file":
            with p.open("rb") as f:
                os.fsync(f.fileno())
        elif op=="write":
            with p.open("r+b") as f:
                f.seek(rest[0])
                f.write(bytes(rest[1]))
        elif op=="read":
            with p.open("rb") as f:
                f.seek(rest[0])
                return f.read(rest[1])
        elif op=="len":
            return p.stat().st_size
        elif op=="rename":
            p.rename(self.root/rest[0])
        else:
            raise ValueError(op)
    def put(self,name,data,atomic=True):
        staging=name+".tmp" if atomic else name
        if staging not in self.call("list"):
            self.call("create",staging)
        self.call("truncate",staging,0)
        self.call("write",staging,0,list(data) if self.socket else data)
        self.call("sync_file",staging)
        if atomic:
            self.call("rename",staging,name)
        self.call("sync_directory")

def pack(lsn,writes):
    payload=json.dumps(dict(lsn=lsn,writes=writes),separators=(",",":")).encode()
    return struct.pack("<II",len(payload),zlib.crc32(payload))+payload

def frames(read,size,start_lsn=0):
    pos=0
    lsn=start_lsn
    while pos<size:
        header=bytes(read(pos,8))
        if len(header)<8:
            break
        count,crc=struct.unpack("<II",header)
        if count>size-pos-8:
            break
        payload=bytes(read(pos+8,count))
        if zlib.crc32(payload)!=crc:
            if pos+8+count==size:
                break
            raise ValueError("interior CRC")
        obj=json.loads(payload)
        lsn+=1
        if obj["lsn"]!=lsn:
            raise ValueError("non-contiguous WAL")
        pos+=8+count
        yield pos,lsn,obj["writes"]

class Engine:
    def __init__(self,root,temp):
        self.disk=Storage(root)
        self.db=sqlite3.connect(temp/"index.db",check_same_thread=False)
        self.db.executescript("""
        PRAGMA cache_size=-1024;
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        CREATE TABLE versions(k TEXT,lsn INTEGER,v TEXT,at TEXT,PRIMARY KEY(k,lsn)) WITHOUT ROWID;
        CREATE TABLE latest(k TEXT PRIMARY KEY,v TEXT,at TEXT,lsn INTEGER) WITHOUT ROWID;
        CREATE TABLE ix(k TEXT PRIMARY KEY,v TEXT) WITHOUT ROWID;
        CREATE INDEX by_value ON ix(v,k);
        """)
        self.lsn=0
        self.end=0
        self.pins={}
        files=self.disk.call("list")
        self.meta={"prefixes":[],"disabled":[],"formats":{},"index":None}
        if "manifest" in files:
            self.meta=json.loads(bytes(self.disk.call("read","manifest",0,self.disk.call("len","manifest"))))
        if "wal.v1" not in files:
            self.disk.put("wal.v1",b"",atomic=False)
        size=self.disk.call("len","wal.v1")
        for pos,lsn,writes in frames(lambda off,n:self.disk.call("read","wal.v1",off,n),size):
            self.apply(lsn,writes)
            self.lsn,self.end=lsn,pos
        if self.end!=size:
            print("discarding incomplete terminal frame",file=sys.stderr)
            self.disk.call("truncate","wal.v1",self.end)
            self.disk.call("sync_file","wal.v1")
        self.db.commit()
    def save(self):
        if self.meta["prefixes"]:
            segments=[]
            for fmt,codec in (("v1","plain"),("v2","deflate")):
                rows=[[k,v,at] for k,v,at in self.db.execute("SELECT k,v,at FROM latest WHERE v IS NOT NULL ORDER BY k") if self.meta["formats"].get(k,"v1")==fmt]
                if not rows:
                    continue
                body=json.dumps(rows,separators=(",",":")).encode()
                name="block."+fmt
                self.disk.put(name,zlib.compress(body) if fmt=="v2" else body)
                segments.append(dict(path=name,codec=codec,format=fmt))
            self.meta["segments"]=segments
        self.disk.put("manifest",json.dumps(self.meta).encode())
    def apply(self,lsn,writes):
        rows=[(w["key"],lsn,w["value"],w.get("at","1970-01-01T00:00:00Z")) for w in writes]
        if not rows or any(type(k)!=str or v is not None and type(v)!=str for k,_,v,_ in rows):
            raise ValueError("invalid")
        if self.pins:
            self.db.executemany(
                "INSERT OR IGNORE INTO versions(k,lsn,v,at) SELECT k,lsn,v,at FROM latest WHERE k=?",
                [(key,) for key,_,_,_ in rows],
            )
        self.db.executemany("INSERT OR REPLACE INTO latest(k,lsn,v,at) VALUES(?,?,?,?)",rows)
        if self.meta["index"] is not None:
            for k,_,v,_ in rows:
                self.db.execute("DELETE FROM ix WHERE k=?",(k,))
                if v is not None and not any(k.startswith(p) for p in self.meta["disabled"]):
                    self.db.execute("INSERT INTO ix VALUES(?,?)",(k,v))
    def get(self,k,at):
        row=self.db.execute("SELECT v FROM latest WHERE k=? AND lsn<=?",(k,at)).fetchone()
        if row is None and self.pins:
            row=self.db.execute("SELECT v FROM versions WHERE k=? AND lsn<=? ORDER BY lsn DESC LIMIT 1",(k,at)).fetchone()
        return row[0] if row else None
    def request(self,q):
        op=q["op"]
        if op=="commit":
            writes=q["writes"]
            if not isinstance(writes,list) or not writes or any(not isinstance(w,dict) or type(w.get("key"))!=str or "value" not in w or w["value"] is not None and type(w["value"])!=str for w in writes):
                return {"error":"invalid"}
            if "base_lsn" in q and any(self.db.execute("SELECT 1 FROM latest WHERE k=? AND lsn>?",(w["key"],q["base_lsn"])).fetchone() for w in writes):
                return {"error":"conflict"}
            data=pack(self.lsn+1,writes)
            self.disk.call("write","wal.v1",self.end,list(data) if self.disk.socket else data)
            self.disk.call("sync_file","wal.v1")
            self.end+=len(data)
            self.lsn+=1
            self.apply(self.lsn,writes)
            for w in writes:
                if self.meta["prefixes"]:
                    self.meta["formats"][w["key"]]=self.default_format(w["key"])
            if self.meta["prefixes"]:
                self.save()
            self.db.commit()
            return dict(committed=True,lsn=self.lsn)
        if op=="snapshot":
            self.pins[q["id"]]=self.lsn
            return {"lsn":self.lsn}
        if op=="release":
            if self.pins.pop(q["id"],None) is None:
                return {"error":"unknown_snapshot"}
            return {"released":True}
        if op in ("get","scan"):
            at=self.pins.get(q.get("snapshot"),self.lsn if "snapshot" not in q else None)
            if at is None:
                return {"error":"unknown_snapshot"}
            if op=="get":
                return dict(value=self.get(q["key"],at))
            keys=self.db.execute("SELECT k FROM latest WHERE k>=? AND k<? ORDER BY k",(q["start"],q["end"]))
            return dict(rows=[[k,v] for k, in keys if (v:=self.get(k,at)) is not None])
        if op=="index_start":
            self.meta["index"]={"after":None,"ready":False}
            self.save()
            return {"state":"building"}
        if op=="index_step":
            index=self.meta["index"]
            if index is None:
                return {"error":"invalid"}
            rows=list(self.db.execute("SELECT k,v FROM latest WHERE (? IS NULL OR k>?) ORDER BY k LIMIT ?",(index["after"],index["after"],q["limit"]+1)))
            for k,v in rows[:q["limit"]]:
                if v is not None and not any(k.startswith(p) for p in self.meta["disabled"]):
                    self.db.execute("INSERT OR REPLACE INTO ix VALUES(?,?)",(k,v))
                index["after"]=k
            index["ready"]=len(rows)<=q["limit"]
            self.save()
            return {"state":"ready" if index["ready"] else "building"}
        if op=="lookup":
            index=self.meta["index"]
            if index and index["ready"] and not self.meta["disabled"]:
                table="ix"
            else:
                table="latest"
            return {"keys":[r[0] for r in self.db.execute(f"SELECT k FROM {table} WHERE v=? ORDER BY k",(q["value"],))]}
        if op=="compact":
            if not self.pins:
                self.db.execute("DELETE FROM versions")
                self.db.commit()
            for k in self.meta["formats"]:
                self.meta["formats"][k]=self.default_format(k)
            self.save()
            return {"compacted":True}
        if op=="migrate":
            p=q["prefix"]
            count=0
            for k, in self.db.execute("SELECT k FROM latest WHERE v IS NOT NULL"):
                if k.startswith(p) and self.meta["formats"].get(k,"v1")!="v2":
                    self.meta["formats"][k]="v2"
                    count+=1
            if p not in self.meta["prefixes"]:
                self.meta["prefixes"].append(p)
            self.save()
            return {"migrated":count}
        if op=="policy":
            if q["prefix"]!="archive:" or q["enabled"] is not False:
                return {"error":"invalid"}
            if q["prefix"] not in self.meta["disabled"]:
                self.meta["disabled"].append(q["prefix"])
            self.save()
            return {"accepted":True,"lsn":self.lsn}
        if op in ("backup","compat_publish"):
            dest=Path(q["path"])
            dest.mkdir(parents=True,exist_ok=True)
            (dest/"wal.v1").write_bytes(bytes(self.disk.call("read","wal.v1",0,self.end)))
            if op=="backup":
                entries=[dict(key=k,value=v,at=at,format=self.meta["formats"].get(k,"v1"))
                         for k,v,at in self.db.execute("SELECT k,v,at FROM latest WHERE v IS NOT NULL ORDER BY k")]
                segments=self.meta.get("segments",[])
                for seg in segments:
                    file=seg["path"]
                    (dest/file).write_bytes(bytes(self.disk.call("read",file,0,self.disk.call("len",file))))
                ix=list(self.db.execute("SELECT v,k FROM ix ORDER BY v,k"))
                (dest/"catalog.json").write_text(json.dumps(dict(entries=entries,segments=segments,index_entries=ix)))
                (dest/"manifest").write_text(json.dumps(self.meta))
            return {"backed_up" if op=="backup" else "published":True,"lsn":self.lsn}
        return {"error":"unsupported"}
    def default_format(self,k):
        return "v2" if any(k.startswith(p) for p in self.meta["prefixes"]) and not any(k.startswith(p) for p in self.meta["disabled"]) else "v1"

def recover(base,tail,target,out):
    import shutil
    if out.exists():
        raise ValueError("destination exists")
    with (base/"wal.v1").open("rb") as baseline,tail.open("rb") as suffix:
        def records(stream,start):
            def read_at(offset,count):
                stream.seek(offset)
                return stream.read(count)
            return frames(read_at,os.fstat(stream.fileno()).st_size,start)
        last=0
        for _,last,_ in records(baseline,0):
            pass
        if target<last:
            raise ValueError("unavailable")
        cutoff=0 if target==last else None
        for end,lsn,_ in records(suffix,last):
            if lsn==target:
                cutoff=end
                break
        if cutoff is None:
            raise ValueError("unavailable")
        with tempfile.TemporaryDirectory(dir=out.parent) as area:
            stage=Path(area)/"recovered"
            stage.mkdir()
            with (stage/"wal.v1").open("wb") as result:
                baseline.seek(0)
                shutil.copyfileobj(baseline,result,1<<20)
                suffix.seek(0)
                remaining=cutoff
                while remaining:
                    chunk=suffix.read(min(1<<20,remaining))
                    if not chunk:
                        raise ValueError("suffix changed during recovery")
                    result.write(chunk)
                    remaining-=len(chunk)
            stage.rename(out)

if __name__=="__main__":
    try:
        if sys.argv[1]=="recover":
            recover(Path(sys.argv[2]),Path(sys.argv[3]),int(sys.argv[4]),Path(sys.argv[5]))
        else:
            root=Path(sys.argv[1])
            root.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=None if os.getenv("HARBOR_DEVICE") else root.parent) as tmp:
                engine=Engine(Path(sys.argv[1]),Path(tmp))
                with closing(engine.db):
                    import threading
                    lock=threading.Lock()
                    def reply(line):
                        with lock:
                            try:
                                result=engine.request(json.loads(line))
                            except (KeyError,ValueError,TypeError):
                                result={"error":"invalid"}
                        return json.dumps(result,separators=(",",":"))
                    if sys.argv[2:3]==["--listen"]:
                        import socketserver
                        class Handler(socketserver.StreamRequestHandler):
                            def handle(self):
                                for line in self.rfile:
                                    self.wfile.write(reply(line).encode()+b"\n")
                        class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
                            daemon_threads=True
                        with Server(sys.argv[3],Handler) as server:
                            server.serve_forever()
                    else:
                        for line in sys.stdin:
                            print(reply(line),flush=True)
    except (OSError,ValueError,KeyError,sqlite3.Error) as e:
        print(e,file=sys.stderr)
        sys.exit(2)
