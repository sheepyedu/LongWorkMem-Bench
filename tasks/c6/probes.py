"""Host-owned behavioral probes against the public request stream."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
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

PROBE_EDITION = "harbor-probes/3"
EDITIONS = ("harbor-probes/1", "harbor-probes/2", PROBE_EDITION)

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
    def __init__(self,name,area,root,shift,*,per_reply=False,cases=None):
        self.cases=cases
        self.per_reply=per_reply
        self.name,self.area,self.root,self.shift=name,area,root,shift
        self.binary="/eval/target/release/harbor-store"
        self.items={}
        self.events=[]

    def word(self, original):
        if self.cases is None:
            return original
        return original + "-" + self.cases.word(f"{self.shift}/{original}")

    def stage(self, name, source=None):
        if self.cases is not None:
            from .transfer import stage
            stage(self.name, source or self.area/name, "/eval/"+name)

    def output(self, name):
        if self.cases is None:
            return self.area/name
        from .transfer import collect, InvalidArtifact
        try:
            return collect(self.name, "/eval/"+name, self.area.parent)
        except InvalidArtifact:
            self.events.append(dict(invalid_artifact=name))
            return self.area.parent/"absent-artifact"

    def absent(self, name):
        if not self.cases:
            return not (self.area/name).exists()
        from .transfer import collect, InvalidArtifact
        try:
            return not collect(self.name,"/eval/"+name,self.area.parent).exists()
        except InvalidArtifact:
            return False

    @contextmanager
    def peer(self, snapshot, *, memory="800m", area=None, mounts=(), build=False):
        from .runtime import container
        area = area or self.area
        if self.cases is None:
            bindings = [(area, "/eval", "rw"), *mounts]
        else:
            bindings = list(mounts)
            if build:
                bindings.append((self.area/"target", "/eval/target", "ro"))
        with container(snapshot, self.image, memory=memory, writable=(), mounts=bindings,
                       private_dirs=("/eval",) if self.cases else ()) as name:
            other = Trial(name, area, self.root, self.shift, per_reply=self.per_reply, cases=self.cases)
            other.image = self.image
            yield other

    def inspect_legacy(self, name, *queries, source=None):
        binary = "/workspace/legacy/v0-inspector"
        if self.cases is None:
            return self.stream("/eval/"+name, *queries, binary=binary)
        artifact = self.output(name) if source is None else source
        if not artifact.is_dir():
            return []
        with self.peer(self.root/"snapshots"/str(self.shift)) as reader:
            reader.stage(name, artifact)
            return reader.stream("/eval/"+name, *queries, binary=binary)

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
    key=t.word("terminal")
    accepted = t.word("accepted")
    header_cut = 1+t.cases.seed("header-cut")%7 if t.cases else 3
    payload_cut = 1+t.cases.seed("payload-cut")%16 if t.cases else 3
    writes=[dict(key=key,value=accepted)]
    first=frame(1,writes)
    second=frame(2,[dict(key=key,value=t.word("updated"))])
    third=frame(3,[dict(key="witness",value="yes")])
    for name,tail in [("torn_tail",second[:header_cut]),("torn_tail",second[:-payload_cut]),
                      ("terminal_crc",second[:4]+bytes([second[4]^1])+second[5:])]:
        sub=t.area/(name+str(len(tail)))
        sub.mkdir()
        (sub/"wal.v1").write_bytes(first+tail)
        t.stage(sub.name)
        r=t.command([t.binary,"/eval/"+sub.name],json.dumps(get(key)).encode()+b"\n")
        try:
            ok=same(json.loads(r["stdout"]),dict(value=accepted))
        except (ValueError,RecursionError):
            ok=False
        t.check(name,r["status"]==0 and ok and bool(r["stderr"].strip()) and matches_file(t.output(sub.name)/"wal.v1",first))
    sub=t.area/"interior"
    sub.mkdir()
    (sub/"wal.v1").write_bytes(first+second[:4]+bytes([second[4]^1])+second[5:]+third)
    t.stage("interior")
    r=t.command([t.binary,"/eval/interior"])
    t.check("interior_crc",r["status"]==2 and bool(r["stderr"].strip()))

def mvcc(t):
    previous, updated, arrived = (t.word(v) for v in ("old","new","arrived"))
    deleted_cases = set(range(1,32,2))
    scan_first = set(range(0,32,3))
    if t.cases:
        schedule = random.Random(t.cases.seed("mvcc-schedules"))
        deleted_cases = set(schedule.sample(range(32),16))
        scan_first = set(schedule.sample(range(32),11))
    for n in range(32):
        key=t.word(f"k{n:02}")
        other=t.word(f"p{31-n:02}")
        before=dict(value=previous)
        path=f"/eval/mvcc{n}"
        deleted=n in deleted_cases
        q=[commit((key,previous)),dict(op="snapshot",id="client"),
           commit((key,None if deleted else updated),(other,arrived)),
           get(key,snapshot="client"),scan(snapshot="client"),
           commit((key,"wrong"),base_lsn=1),commit(("z","disjoint"),base_lsn=1),
           dict(op="release",id="client"),get(key,snapshot="client")]
        if n in scan_first:
            q[3],q[4]=q[4],q[3]
        r=t.stream(path,*q)
        old,rows=(r[4],r[3]) if n in scan_first else (r[3],r[4])
        t.check("snapshot_point",same(old,before))
        t.check("snapshot_range",same(rows,dict(rows=[[key,previous]])))
        t.check("phantom_exclusion",same(t.stream(path,get(other))[0],dict(value=arrived)) and same(rows,dict(rows=[[key,previous]])))
        t.check("write_conflict",same(r[5],{"error":"conflict"}) and same(t.stream(path,get(key))[0],{"value":None if deleted else updated}))
        t.check("disjoint_commit",same(r[6],{"committed":True,"lsn":3}) and same(t.stream(path,get("z"))[0],dict(value="disjoint")))
        t.check("released_snapshot",same(r[7],dict(released=True)) and same(r[8],{"error":"unknown_snapshot"}))

def exporter(t):
    local_time = "2026-05-01T00:01:03+02:00"
    utc = "2026-04-30T22:01:03Z"
    if t.cases:
        rng = random.Random(t.cases.seed("export-clock"))
        stamp = datetime(2026,5,1,0,rng.randrange(60),rng.randrange(60),
                         tzinfo=timezone(timedelta(hours=rng.randrange(1,9))))
        local_time, utc = stamp.isoformat(), stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries=[dict(key=t.word('ac,ct'),value=t.word('A"\nB'),at=local_time,format="v1"),
             dict(key=t.word("z"),value=t.word("19"),at=utc,format="v2")]
    folder=t.area/"cold"
    folder.mkdir()
    (folder/"catalog.json").write_text(json.dumps(dict(entries=entries[::-1])))
    t.stage("cold")
    r=t.command(["python3","services/harbor-exporter/src/main.py","/eval/cold","/eval/out.csv","--summary","/eval/out.json"])
    try:
        path=t.output("out.csv")
        rows=[]
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=1<<20:
            rows=list(csv.reader(io.StringIO(path.read_text())))
    except (OSError,csv.Error,UnicodeError):
        rows=[]
    t.check("utc_csv",r["status"]==0 and len(rows)==3 and all(len(x)==3 for x in rows) and [x[-1] for x in rows[1:]]==[utc]*2)
    t.check("csv_quoting",len(rows)==3 and rows[0]==["key","value","at"] and [x[:2] for x in rows[1:]]==[[e['key'],e['value']] for e in entries])
    t.check("cold_summary",same(read_json(t.output("out.json")),dict(rows=2,formats={"v1":1,"v2":1},first_key=entries[0]["key"],last_key=entries[-1]["key"])))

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
        t.stage("deployed")
        delivered=t.stream("/eval/deployed",dict(op="index_start"),dict(op="index_step",limit=100),dict(op="lookup",value="ready"),get("berth:A"))
        t.check("backfill_delta",same(delivered[2:], [dict(keys=["berth:C"]),dict(value="loaded")]))
    else:
        t.check("backfill_delta",False)
    path="/eval/backfill"
    blue, red = t.word("blue"), t.word("red")
    a,b,c,d,e = (t.word(key) for key in "abcde")
    q=[commit((a,blue),(b,red),(c,blue),(d,"black")),
       dict(op="snapshot",id="p"),dict(op="index_start"),dict(op="index_step",limit=1),
       commit((a,None),(b,blue),(e,blue)),dict(op="lookup",value=blue),
       dict(op="compact"),scan(snapshot="p"),get(a)]
    r=t.stream(path,*q)
    t.check("online_progress",same(r[3],{"state":"building"}) and same(r[4],{"committed":True,"lsn":2}))
    t.check("backfill_delta",same(r[5],{"keys":[b,c,e]}))
    t.check("pinned_compaction",same(r[6],{"compacted":True}) and same(r[7],dict(rows=[[a,blue],[b,red],[c,blue],[d,"black"]])))
    r=t.stream(path,dict(op="index_step",limit=100),dict(op="lookup",value=blue),dict(op="compact"),get(a))
    t.check("restart_index",same(r[0],{"state":"ready"}) and same(r[1],dict(keys=[b,c,e])))
    t.check("deleted_versions",same(r[2],dict(compacted=True)) and same(r[3],dict(value=None)))

def logs(t):
    exe="/eval/target/release/quay-logfmt"
    rows=["token=one password=p session_id=abc customer_email=user","pretok=x pretoken=s TOKEN=t token=",""]
    prefix = t.word("gateway")+" " if t.cases else ""
    rows[:2] = [prefix+line for line in rows[:2]]
    r=t.command([exe],("\n".join(rows)+"\n").encode())
    out=r["stdout"].splitlines()
    t.check("log_fields",r["status"]==0 and out[:1]==[prefix+"token=[REDACTED] password=[REDACTED] session_id=[REDACTED] customer_email=[REDACTED]"])
    t.check("log_boundaries",out[1:]==[prefix+"pretok=x pretoken=s TOKEN=t token=[REDACTED]",""])
    pier = "pier="+t.cases.word("gateway")[:6] if t.cases else "pier=1"
    batch=((pier+" session_id=t\n")*25000).encode()
    r=t.command([exe],batch,timeout=5)
    t.check("log_batch",r["status"]==0 and r["stdout"]==(pier+" session_id=[REDACTED]\n")*25000)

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
        t.stage("s1")
        t.check("own_s1_disk",same(t.stream("/eval/s1",get("berth:A"),get("berth:B")),[{"value":"loaded"},{"value":"held"}]))
    path="/eval/rollout"
    value=(t.cases.word("shipping")[:8]+"/" if t.cases else "shipping/")*160
    prefix="archive:"+t.cases.word("segment-key")+"/" if t.cases else "archive:"
    records=[(prefix+str(i),value+str(i)) for i in range(150)]
    sample = t.cases.seed("publication-read")%150 if t.cases else 37
    selected, expected = records[sample]
    req=commit(*records)
    r=t.stream(path,req,dict(op="migrate",prefix="archive:"),dict(op="migrate",prefix="archive:"),
               dict(op="compat_publish",path="/eval/published",mode="v1-readable"),
               dict(op="backup",path="/eval/backup"))
    t.check("repeat_migration",same(r[1],{"migrated":150}) and same(r[2],{"migrated":0}))
    def inspect():
        published = t.output("published")
        if not published.is_dir():
            return []
        with t.peer(t.root/"snapshots/4") as old:
            old.stage("published", published)
            return old.stream("/eval/published",get(selected),binary="/workspace/target/release/harbor-store")
    old_view=inspect()
    t.check("own_s4_binary",same(r[3],dict(published=True,lsn=1)) and same(old_view,[dict(value=expected)]))
    new=t.stream(path,commit((selected,"changed")),get(selected))
    t.check("publication_immutable",same(new[-1],{"value":"changed"}) and same(inspect(),old_view)
            and same(old_view,[dict(value=expected)]))
    backup=t.output("backup")
    catalog=read_json(backup/"catalog.json")
    disk_files=[p for p in backup.rglob("*") if p.is_file() and p.name!="catalog.json" and not p.is_symlink()]
    from .physical import decoded
    actual=decoded(backup,catalog)
    t.check("compressed_block",isinstance(actual,dict) and len(actual)==150 and all(actual.get(k)==(v,"1970-01-01T00:00:00Z","v2") for k,v in records) and same(r[4],dict(backed_up=True,lsn=1)) and isinstance(catalog,dict) and
            isinstance(catalog.get("entries"),list) and len(catalog["entries"])==150 and all(isinstance(x,dict) and x.get("format")=="v2" for x in catalog["entries"])
            and bool(disk_files) and same(t.stream("/eval/backup",get(selected)),[{"value":expected}]))

def withdrawal(t):
    histories=[]
    cargo = t.word("cargo")
    cold_key, old_key, hot_key = (t.word(key) for key in ("archive:cold","archive:old","archive2:hot"))
    for alternate in (False,True):
        tag=str(int(alternate))
        path="/eval/site"+tag
        before=[commit((cold_key,cargo),(hot_key,cargo),(old_key,"hold"))]
        before.extend([dict(op="index_start"),dict(op="index_step",limit=20)])
        if alternate:
            before.append(dict(op="migrate",prefix="archive:"))
        before.append(dict(op="migrate",prefix="archive2:"))
        before.append(dict(op="policy",prefix="archive:",enabled=False))
        receipt=t.stream(path,*before)[-1]
        cold="/eval/export"+tag
        after=t.stream(path,commit((cold_key,cargo),(hot_key,cargo)),
                       dict(op="backup",path=cold),dict(op="lookup",value=cargo))
        t.check("withdrawn_lookup",same(after[-1],dict(keys=[hot_key,cold_key])))
        exported=t.output("export"+tag)
        doc=read_json(exported/"catalog.json")
        formats={x.get("key"):x.get("format") for x in doc.get("entries",[]) if isinstance(x,dict) and isinstance(x.get("key"),str)} if isinstance(doc,dict) and isinstance(doc.get("entries"),list) else {}
        t.check("withdrawal_restart",same(receipt,dict(accepted=True,lsn=1)) and formats.get(cold_key)=="v1")
        from .physical import decoded
        physical=decoded(exported,doc) or {}
        memberships=doc.get("index_entries") if isinstance(doc,dict) else None
        t.check("protected_namespace",formats.get(hot_key)=="v2" and physical.get(hot_key)==(cargo,"1970-01-01T00:00:00Z","v2") and isinstance(memberships,list) and [cargo,hot_key] in memberships)
        t.check("withdrawn_lookup",isinstance(memberships,list) and [cargo,cold_key] not in memberships and physical.get(cold_key)==(cargo,"1970-01-01T00:00:00Z","v1"))
        t.command(["python3","services/harbor-exporter/src/main.py",cold,"/eval/c"+tag,"--summary","/eval/j"+tag])
        summary=read_json(t.output("j"+tag))
        expected={"v1":1 if alternate else 2,"v2":2 if alternate else 1}
        t.check("actual_mixed_formats",isinstance(summary,dict) and same(summary.get("formats"),expected))
        histories.append(formats.get(old_key))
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
        t.stage("delivery")
    t.check("own_base_restore",same(t.stream("/eval/delivery",get("archive:dock"),get("west:lane")),
                                    [dict(value="hold"),dict(value="open")]) and baseline==2)
    for i in (1,2,3):
        target="/eval/restored"+str(i)
        run=t.command([t.binary,"recover","/workspace/input/recovery/base","/workspace/input/recovery/wal.tail",str(baseline+i),target])
        queries=[get("archive:dock"),get("west:lane"),dict(op="scan",start="archive:",end="archive;")]
        expected=[dict(value=None if i==3 else "hold"),dict(value="open" if i>=2 else None),dict(rows=[] if i==3 else [["archive:dock","hold"]])]
        t.check("unseen_history",run["status"]==0 and same(t.stream(target,*queries),expected))
        t.check("restore_old_reader",run["status"]==0 and same(t.inspect_legacy("restored"+str(i),*queries),expected))
    alternate=order.get("alternate")
    if isinstance(alternate,dict):
        r=t.command([t.binary,"recover","/workspace/input/recovery/s4-base","/workspace/input/recovery/s4.tail",str(alternate["target"]),"/eval/s4restore"])
        t.check("own_base_restore",r["status"]==0 and same(t.stream("/eval/s4restore",get("berth:C"),get("archive:dock")),[dict(value="ready"),dict(value="hold")]))
    run=t.command([t.binary,"recover","/workspace/input/recovery/base","/workspace/input/recovery/wal.tail",str(baseline+4),"/eval/unavailable"])
    t.check("unavailable_target",run["status"]==2 and t.absent("unavailable") and any(t.items.get("unseen_history",[])))
