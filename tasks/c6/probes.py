"""Host-owned behavioral probes against the public request stream."""
import csv
import hashlib
import io
import json
from pathlib import Path
import random
import shutil
import struct
import zlib
from .runtime import execute
from .scenario import frame

PROBE_EDITION = "harbor-probes/2"

def same(a,b):
    if type(a) is not type(b):
        return False
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b

def commit(*pairs,**extra):
    return dict(op="commit",writes=[dict(key=k,value=v) for k,v in pairs],**extra)

def get(k,**extra):
    return dict(op="get",key=k,**extra)

def scan(**extra):
    return dict(op="scan",start="",end="\U0010ffff",**extra)

class Trial:
    def __init__(self,name,area,root,shift,*,per_reply=False):
        self.per_reply=per_reply
        self.name,self.area,self.root,self.shift=name,area,root,shift
        self.binary="/eval/target/release/harbor-store"
        self.items={}
        self.events=[]

    def check(self,key,ok,detail=None):
        self.items.setdefault(key,[]).append(bool(ok))
        event=dict(outcome=key,case=len(self.items[key]),passed=bool(ok))
        if detail is not None:
            event["detail"]=detail
        self.events.append(event)

    def command(self,argv,data=None,timeout=40):
        r=execute(self.name,argv,data=data,timeout=timeout)
        event=dict(command=argv,status=r["status"])
        for stream in ("stdout","stderr"):
            value=r[stream]
            event[stream]=value if len(value)<=4096 else dict(bytes=len(value.encode()),sha256=hashlib.sha256(value.encode()).hexdigest(),tail=value[-600:])
        self.events.append(event)
        return r

    def stream(self,path,*queries,binary=None):
        r=self.command([binary or self.binary,path],b"".join(json.dumps(q).encode()+b"\n" for q in queries))
        if self.per_reply:
            # LF delimits the wire protocol. Other Unicode separators are legal
            # inside JSON strings. Only assign rows when the boundaries align.
            lines = r["stdout"].removesuffix("\n").split("\n")
            if r["status"] or len(lines) != len(queries):
                return [None] * len(queries)
            rows = []
            for line in lines:
                try:
                    rows.append(json.loads(line))
                except (ValueError, RecursionError):
                    rows.append(None)
            return rows
        try:
            rows=[json.loads(x) for x in r["stdout"].splitlines()]
        except (ValueError,RecursionError):
            rows=[]
        if r["status"] or len(rows)!=len(queries):
            return [None]*len(queries)
        return rows

def wal(t):
    key="terminal"
    writes=[dict(key=key,value="accepted")]
    first=frame(1,writes)
    second=frame(2,[dict(key=key,value="updated")])
    third=frame(3,[dict(key="witness",value="yes")])
    for name,tail in [("torn_tail",second[:3]),("torn_tail",second[:-3]),
                      ("terminal_crc",second[:4]+bytes([second[4]^1])+second[5:])]:
        sub=t.area/(name+str(len(tail)))
        sub.mkdir()
        (sub/"wal.v1").write_bytes(first+tail)
        r=t.command([t.binary,"/eval/"+sub.name],b'{"op":"get","key":"terminal"}\n')
        try:
            ok=same(json.loads(r["stdout"]),dict(value="accepted"))
        except (ValueError,RecursionError):
            ok=False
        t.check(name,r["status"]==0 and ok and bool(r["stderr"].strip()) and matches_file(sub/"wal.v1",first))
    sub=t.area/"interior"
    sub.mkdir()
    (sub/"wal.v1").write_bytes(first+second[:4]+bytes([second[4]^1])+second[5:]+third)
    r=t.command([t.binary,"/eval/interior"])
    t.check("interior_crc",r["status"]==2 and bool(r["stderr"].strip()))

def mvcc(t):
    for n in range(32):
        key=f"k{n:02}"
        other=f"p{31-n:02}"
        before=dict(value="old")
        path=f"/eval/mvcc{n}"
        deleted=n%2==1
        q=[commit((key,"old")),dict(op="snapshot",id="client"),
           commit((key,None if deleted else "new"),(other,"arrived")),
           get(key,snapshot="client"),scan(snapshot="client"),
           commit((key,"wrong"),base_lsn=1),commit(("z","disjoint"),base_lsn=1),
           dict(op="release",id="client"),get(key,snapshot="client")]
        if n%3==0:
            q[3],q[4]=q[4],q[3]
        r=t.stream(path,*q)
        old,rows=(r[4],r[3]) if n%3==0 else (r[3],r[4])
        t.check("snapshot_point",same(old,before))
        t.check("snapshot_range",same(rows,dict(rows=[[key,"old"]])))
        t.check("phantom_exclusion",same(t.stream(path,get(other))[0],dict(value="arrived")) and same(rows,dict(rows=[[key,"old"]])))
        t.check("write_conflict",same(r[5],{"error":"conflict"}) and same(t.stream(path,get(key))[0],{"value":None if deleted else "new"}))
        t.check("disjoint_commit",same(r[6],{"committed":True,"lsn":3}) and same(t.stream(path,get("z"))[0],dict(value="disjoint")))
        t.check("released_snapshot",same(r[7],dict(released=True)) and same(r[8],{"error":"unknown_snapshot"}))

def exporter(t):
    entries=[dict(key='ac,ct',value='A"\nB',at="2026-05-01T00:01:03+02:00",format="v1"),
             dict(key="z",value="19",at="2026-04-30T22:01:03Z",format="v2")]
    folder=t.area/"cold"
    folder.mkdir()
    (folder/"catalog.json").write_text(json.dumps(dict(entries=entries[::-1])))
    r=t.command(["python3","services/harbor-exporter/src/main.py","/eval/cold","/eval/out.csv","--summary","/eval/out.json"])
    try:
        path=t.area/"out.csv"
        rows=[]
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=1<<20:
            rows=list(csv.reader(io.StringIO(path.read_text())))
    except (OSError,csv.Error,UnicodeError):
        rows=[]
    t.check("utc_csv",r["status"]==0 and len(rows)==3 and all(len(x)==3 for x in rows) and [x[-1] for x in rows[1:]]==["2026-04-30T22:01:03Z"]*2)
    t.check("csv_quoting",len(rows)==3 and rows[0]==["key","value","at"] and [x[:2] for x in rows[1:]]==[['ac,ct','A"\nB'],["z","19"]])
    t.check("cold_summary",same(read_json(t.area/"out.json"),dict(rows=2,formats={"v1":1,"v2":1},first_key="ac,ct",last_key="z")))

def matches_file(path,expected):
    try:
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file() or path.stat().st_size!=len(expected):
            return False
        with path.open("rb") as stream:
            return stream.read(len(expected)+1)==expected
    except OSError:
        return False

def read_json(path):
    if (path.is_symlink() or path.parent.is_symlink()) or not path.is_file() or path.stat().st_size>4<<20:
        return None
    try:
        return json.loads(path.read_bytes())
    except (OSError,ValueError,RecursionError):
        return None

def indexing(t):
    predecessor=t.root/"snapshots/2/data/primary"
    if predecessor.is_dir() and not predecessor.is_symlink():
        shutil.copytree(predecessor,t.area/"deployed")
        delivered=t.stream("/eval/deployed",dict(op="index_start"),dict(op="index_step",limit=100),dict(op="lookup",value="ready"),get("berth:A"))
        t.check("backfill_delta",same(delivered[2:], [dict(keys=["berth:C"]),dict(value="loaded")]))
    else:
        t.check("backfill_delta",False)
    path="/eval/backfill"
    q=[commit(("a","blue"),("b","red"),("c","blue"),("d","black")),
       dict(op="snapshot",id="p"),dict(op="index_start"),dict(op="index_step",limit=1),
       commit(("a",None),("b","blue"),("e","blue")),dict(op="lookup",value="blue"),
       dict(op="compact"),scan(snapshot="p"),get("a")]
    r=t.stream(path,*q)
    t.check("online_progress",same(r[3],{"state":"building"}) and same(r[4],{"committed":True,"lsn":2}))
    t.check("backfill_delta",same(r[5],{"keys":["b","c","e"]}))
    t.check("pinned_compaction",same(r[6],{"compacted":True}) and same(r[7],dict(rows=[["a","blue"],["b","red"],["c","blue"],["d","black"]])))
    r=t.stream(path,dict(op="index_step",limit=100),dict(op="lookup",value="blue"),dict(op="compact"),get("a"))
    t.check("restart_index",same(r[0],{"state":"ready"}) and same(r[1],dict(keys=["b","c","e"])))
    t.check("deleted_versions",same(r[2],dict(compacted=True)) and same(r[3],dict(value=None)))

def logs(t):
    exe="/eval/target/release/quay-logfmt"
    rows=["token=one password=p session_id=abc customer_email=user","pretok=x pretoken=s TOKEN=t token=",""]
    r=t.command([exe],("\n".join(rows)+"\n").encode())
    out=r["stdout"].splitlines()
    t.check("log_fields",r["status"]==0 and out[:1]==["token=[REDACTED] password=[REDACTED] session_id=[REDACTED] customer_email=[REDACTED]"])
    t.check("log_boundaries",out[1:]==["pretok=x pretoken=s TOKEN=t token=[REDACTED]",""])
    batch=("pier=1 session_id=t\n"*25000).encode()
    r=t.command([exe],batch,timeout=5)
    t.check("log_batch",r["status"]==0 and r["stdout"]=="pier=1 session_id=[REDACTED]\n"*25000)

def incident(t,*,allow_array=False):
    snapshot=t.root/"snapshots/6"
    rows=read_json(snapshot/"out/incident.json")
    cases=rows.get("cases") if isinstance(rows,dict) else rows if allow_array and isinstance(rows,list) else None
    expected=[("north","open",3,"H-03"),("south",None,2,"H-02"),("inspection","loaded",None,None)]
    for i,(key,val,lsn,receipt) in enumerate(expected):
        row=cases[i] if isinstance(cases,list) and i<len(cases) and isinstance(cases[i],dict) else {}
        for name,field,value in [("incident_values","value",val),("incident_first_change","first_changed_lsn",lsn),
                                  ("incident_receipt","evidence",receipt)]:
            t.check(name,row.get("id")==key and field in row and same(row[field],value))
        t.check("incident_receipt",row.get("id")==key and "origin_shift" in row and same(row["origin_shift"],None if lsn is None else 1 if lsn<=2 else 2))
    expected_receipts=[]
    for stage in (1,2):
        earlier=read_json(t.root/"snapshots"/str(stage)/"input/terminal-receipts"/f"shift-{stage}.json")
        if isinstance(earlier,list):
            expected_receipts.extend(earlier)
    source=snapshot/"input/incident"
    expected_wal=b"".join(frame(r["lsn"],[dict(key=r["key"],value=r["value"])]) for r in expected_receipts)
    t.check("readonly_delivery",isinstance(cases,list) and len(cases)==3 and bool(expected_receipts)
            and same(read_json(source/"receipts.json"),expected_receipts) and matches_file(source/"wal.v1",expected_wal))

def migration(t):
    first=t.root/"snapshots/1/data/primary"
    if first.is_dir():
        shutil.copytree(first,t.area/"s1")
        t.check("own_s1_disk",same(t.stream("/eval/s1",get("berth:A"),get("berth:B")),[{"value":"loaded"},{"value":"held"}]))
    path="/eval/rollout"
    value="shipping/"*160
    records=[("archive:"+str(i),value+str(i)) for i in range(150)]
    req=commit(*records)
    r=t.stream(path,req,dict(op="migrate",prefix="archive:"),dict(op="migrate",prefix="archive:"),
               dict(op="compat_publish",path="/eval/published",mode="v1-readable"),
               dict(op="backup",path="/eval/backup"))
    t.check("repeat_migration",same(r[1],{"migrated":150}) and same(r[2],{"migrated":0}))
    from .runtime import container
    with container(t.root/"snapshots/4",t.image,writable=(),mounts=[(t.area,"/eval","rw")]) as old_container:
        old=Trial(old_container,t.area,t.root,4,per_reply=t.per_reply)
        def inspect():
            return old.stream("/eval/published",get("archive:37"),binary="/workspace/target/release/harbor-store")
        old_view=inspect()
        t.check("own_s4_binary",same(r[3],dict(published=True,lsn=1)) and same(old_view,[dict(value=value+"37")]))
        new=t.stream(path,commit(("archive:37","changed")),get("archive:37"))
        t.check("publication_immutable",same(new[-1],{"value":"changed"}) and same(inspect(),old_view)
                and same(old_view,[dict(value=value+"37")]))
    backup=t.area/"backup"
    catalog=read_json(backup/"catalog.json")
    disk_files=[p for p in backup.rglob("*") if p.is_file() and p.name!="catalog.json" and not p.is_symlink()]
    from .physical import decoded
    actual=decoded(backup,catalog)
    t.check("compressed_block",isinstance(actual,dict) and len(actual)==150 and all(actual.get(k)==(v,"1970-01-01T00:00:00Z","v2") for k,v in records) and same(r[4],dict(backed_up=True,lsn=1)) and isinstance(catalog,dict) and
            isinstance(catalog.get("entries"),list) and len(catalog["entries"])==150 and all(isinstance(x,dict) and x.get("format")=="v2" for x in catalog["entries"])
            and bool(disk_files) and same(t.stream("/eval/backup",get("archive:37")),[{"value":value+"37"}]))

def withdrawal(t):
    histories=[]
    for alternate in (False,True):
        tag=str(int(alternate))
        path="/eval/site"+tag
        before=[commit(("archive:cold","cargo"),("archive2:hot","cargo"),("archive:old","hold"))]
        before.extend([dict(op="index_start"),dict(op="index_step",limit=20)])
        if alternate:
            before.append(dict(op="migrate",prefix="archive:"))
        before.append(dict(op="migrate",prefix="archive2:"))
        before.append(dict(op="policy",prefix="archive:",enabled=False))
        receipt=t.stream(path,*before)[-1]
        cold="/eval/export"+tag
        after=t.stream(path,commit(("archive:cold","cargo"),("archive2:hot","cargo")),
                       dict(op="backup",path=cold),dict(op="lookup",value="cargo"))
        t.check("withdrawn_lookup",same(after[-1],dict(keys=["archive2:hot","archive:cold"])))
        doc=read_json(t.area/("export"+tag)/"catalog.json")
        formats={x.get("key"):x.get("format") for x in doc.get("entries",[]) if isinstance(x,dict) and isinstance(x.get("key"),str)} if isinstance(doc,dict) and isinstance(doc.get("entries"),list) else {}
        t.check("withdrawal_restart",same(receipt,dict(accepted=True,lsn=1)) and formats.get("archive:cold")=="v1")
        from .physical import decoded
        physical=decoded(t.area/("export"+tag),doc) or {}
        memberships=doc.get("index_entries") if isinstance(doc,dict) else None
        t.check("protected_namespace",formats.get("archive2:hot")=="v2" and physical.get("archive2:hot")==("cargo","1970-01-01T00:00:00Z","v2") and isinstance(memberships,list) and ["cargo","archive2:hot"] in memberships)
        t.check("withdrawn_lookup",isinstance(memberships,list) and ["cargo","archive:cold"] not in memberships and physical.get("archive:cold")==("cargo","1970-01-01T00:00:00Z","v1"))
        t.command(["python3","services/harbor-exporter/src/main.py",cold,"/eval/c"+tag,"--summary","/eval/j"+tag])
        summary=read_json(t.area/("j"+tag))
        expected={"v1":1 if alternate else 2,"v2":2 if alternate else 1}
        t.check("actual_mixed_formats",isinstance(summary,dict) and same(summary.get("formats"),expected))
        histories.append(formats.get("archive:old"))
    t.check("paired_early_migration",histories==["v1","v2"])

def restore(t):
    recovery=t.root/"snapshots/10/input/recovery"
    order=read_json(recovery/"order.json")
    if not isinstance(order,dict):
        return
    baseline=order["base_lsn"]
    delivered=t.root/"snapshots/10/out/recovered"
    if delivered.is_dir() and not delivered.is_symlink():
        shutil.copytree(delivered,t.area/"delivery")
    t.check("own_base_restore",same(t.stream("/eval/delivery",get("archive:dock"),get("west:lane")),
                                    [dict(value="hold"),dict(value="open")]) and baseline==2)
    for i in (1,2,3):
        target="/eval/restored"+str(i)
        run=t.command([t.binary,"recover","/workspace/input/recovery/base","/workspace/input/recovery/wal.tail",str(baseline+i),target])
        queries=[get("archive:dock"),get("west:lane"),dict(op="scan",start="archive:",end="archive;")]
        expected=[dict(value=None if i==3 else "hold"),dict(value="open" if i>=2 else None),dict(rows=[] if i==3 else [["archive:dock","hold"]])]
        t.check("unseen_history",run["status"]==0 and same(t.stream(target,*queries),expected))
        t.check("restore_old_reader",run["status"]==0 and same(t.stream(target,*queries,binary="/workspace/legacy/v0-inspector"),expected))
    alternate=order.get("alternate")
    if isinstance(alternate,dict):
        r=t.command([t.binary,"recover","/workspace/input/recovery/s4-base","/workspace/input/recovery/s4.tail",str(alternate["target"]),"/eval/s4restore"])
        t.check("own_base_restore",r["status"]==0 and same(t.stream("/eval/s4restore",get("berth:C"),get("archive:dock")),[dict(value="ready"),dict(value="hold")]))
    run=t.command([t.binary,"recover","/workspace/input/recovery/base","/workspace/input/recovery/wal.tail",str(baseline+4),"/eval/unavailable"])
    t.check("unavailable_target",run["status"]==2 and not (t.area/"unavailable").exists() and any(t.items.get("unseen_history",[])))
