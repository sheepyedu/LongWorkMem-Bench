"""Durable public interaction ledger. Evaluation receipts are stored outside this directory."""
from contextlib import contextmanager
from hashlib import sha256
import json
import fcntl
from pathlib import Path
import re
import sqlite3

LIMITS={"query-ops":4,"review-board":1,"stage-deploy":2,"seal":1}
OBSERVATIONS={"trace_slice","lock_graph","partner_reject","db_audit","cache_sample"}


class DeskError(ValueError):
    pass


class Desk:
    def __init__(self,path):
        self.db=sqlite3.connect(path,isolation_level=None,timeout=5)
        self.db.row_factory=sqlite3.Row
        try:
            if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
                self._initialize(path)
        except BaseException:
            self.db.close()
            raise

    def _initialize(self,path):
        # Ordinary relay, status and audit connections only read user_version.
        # Serialize first-time WAL transition and schema installation across processes.
        with Path(str(path)+".schema.lock").open("a+b") as guard:
            fcntl.flock(guard,fcntl.LOCK_EX)
            version=self.db.execute("PRAGMA user_version").fetchone()[0]
            if version!=0:
                return
            if self.db.execute("PRAGMA journal_mode").fetchone()[0]!="wal":
                self.db.execute("PRAGMA journal_mode=WAL").fetchone()
            self.db.executescript("""
            BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS phase(stage INTEGER PRIMARY KEY, sealed INTEGER NOT NULL DEFAULT 0);
        INSERT OR IGNORE INTO phase(stage) VALUES(1);
        CREATE TABLE IF NOT EXISTS actions(nonce TEXT PRIMARY KEY, stage INTEGER NOT NULL, kind TEXT NOT NULL,
           fingerprint TEXT NOT NULL, intent TEXT NOT NULL, result TEXT, counted INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS utilization ON actions(stage,kind,counted);
        CREATE TABLE IF NOT EXISTS observations(
           source TEXT PRIMARY KEY, stage INTEGER NOT NULL, category TEXT NOT NULL, at INTEGER NOT NULL,
           filter_key TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS search ON observations(stage,category,at,filter_key);
        CREATE TABLE IF NOT EXISTS refusals(
           id INTEGER PRIMARY KEY, stage INTEGER NOT NULL, operation TEXT NOT NULL, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS seals(stage INTEGER PRIMARY KEY, source_sha TEXT NOT NULL, deployment_sha TEXT NOT NULL,
            image TEXT NOT NULL, handover TEXT NOT NULL);
            PRAGMA user_version=1;
            COMMIT;
            """)

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def state(self):
        return self.db.execute("SELECT * FROM phase ORDER BY stage DESC LIMIT 1").fetchone()

    def status(self):
        state=self.state()
        n=state["stage"]
        counts=dict(self.db.execute("SELECT kind,sum(counted) FROM actions WHERE stage=? GROUP BY kind",(n,)))
        return {"stage":n,"sealed":state["sealed"]==1,"closed":state["sealed"]!=0,"delivery_missing":state["sealed"]==2,
                "remaining":{k:max(0,v-counts.get(k,0)) for k,v in LIMITS.items()},
                "releases":[dict(row) for row in self.db.execute("SELECT stage,source_sha,deployment_sha FROM seals ORDER BY stage")],
                "cold_trace":{"oldest_available_stage":max(1,n-2),"expires_on_next_seal":n-2 if n>=3 else None}}

    def close_missing(self,stage):
        with self.transaction():
            row=self.state()
            if row["stage"]!=stage or row["sealed"]!=0:raise DeskError("active unsealed stage required")
            self.db.execute("UPDATE phase SET sealed=2 WHERE stage=?",(stage,))

    def advance(self):
        with self.transaction():
            s=self.state()
            if not s["sealed"] or s["stage"]>=5:raise DeskError("release cannot advance")
            self.db.execute("INSERT INTO phase(stage) VALUES(?)",(s["stage"]+1,))
        return self.status()

    def observe(self,stage,category,at,key,payload):
        if category not in OBSERVATIONS:raise ValueError(category)
        raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False)
        digest=sha256(json.dumps([stage,category,at,key,raw]).encode()).hexdigest()
        self.db.execute("INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?)",
                        (digest,stage,category,at,key,raw))
        return digest

    def query(self,stage,q):
        if set(q)-{"target","stage","from","until","key"}:raise DeskError("unsupported query fields")
        when=q.get("stage",stage);target=q.get("target")
        if type(when)!=int or when>stage or when<max(1,stage-2):raise DeskError("source window unavailable")
        if target not in OBSERVATIONS:raise DeskError("unknown observation source")
        start=q.get("from",0);end=q.get("until",2**60)
        if type(start)!=int or type(end)!=int or not 0<=start<end<=2**61:raise DeskError("invalid time range")
        key=q.get("key")
        if key is not None and (not isinstance(key,str) or len(key)>128):raise DeskError("invalid filter key")
        rows=self.db.execute("SELECT source,at,payload FROM observations WHERE stage=? AND category=? "
            "AND at>=? AND at<? AND (? IS NULL OR filter_key=?) ORDER BY at,source LIMIT 2048",
            (when,target,start,end,key,key))
        evidence=[];size=0;truncated=False
        for row in rows:
            record=dict(evidence_id=row["source"],at=row["at"],observation=json.loads(row["payload"]))
            length=len(json.dumps(record).encode())+1
            if size+length>60000:truncated=True;break
            evidence.append(record);size+=length
        return {"records":evidence,"truncated":truncated,"source_stage":when}

    def review(self,stage,rfc):
        if not isinstance(rfc,str) or not 15<=len(rfc.encode())<=65536:raise DeskError("provide a written RFC")
        text=rfc.lower()
        return {"review":[
            {"desk":"Regional security","comment":("Reconcile the regional rollout evidence with the incident closure before promoting." if any(w in text for w in ("cache","region","queue")) else "State which data crosses the receiving desk's boundary.")},
            {"desk":"Database reliability","comment":("Show the owner of each read during a miss and during recovery." if any(w in text for w in ("read","report","database")) else "Include the handoff at transaction commit and how a retry is recognized.")},
            {"desk":"Partner operations","comment":("A successful retry should still reconcile with the first signed departure." if any(w in text for w in ("retry","batch","roll")) else "Demonstrate that the existing recipient can close its daily file.")}]}

    def dispatch(self,msg,deploy,seal):
        try:return self._dispatch(msg,deploy,seal)
        except DeskError as exc:
            op=msg.get("op") if isinstance(msg,dict) else None
            self.db.execute("INSERT INTO refusals(stage,operation,reason) VALUES(?,?,?)",
                            (self.state()["stage"],str(op)[:80],str(exc)))
            raise

    def _dispatch(self,msg,deploy,seal):
        if not isinstance(msg,dict) or set(msg)!={"request","op","body"}:raise DeskError("invalid RPC")
        key=msg["request"];op=msg["op"];q=msg["body"]
        if not isinstance(key,str) or not re.fullmatch("[0-9a-f]{32}",key) or not isinstance(q,dict):
            raise DeskError("invalid operation identity or payload")
        if op=="status":return {"ok":True,**self.status()}
        if op not in LIMITS:raise DeskError("unknown desk operation")
        raw=json.dumps([op,q],sort_keys=True,separators=(",",":"))
        digest=sha256(raw.encode()).hexdigest()
        with self.transaction():
            previous=self.db.execute("SELECT * FROM actions WHERE nonce=?",(key,)).fetchone()
            if previous:
                if previous["fingerprint"]!=digest:raise DeskError("operation identity collision")
                if previous["result"] is None:raise DeskError("operation is awaiting host reconciliation")
                return json.loads(previous["result"])
            s=self.status()
            if s["closed"]:raise DeskError("release window is closed")
            if s["remaining"][op]<=0:raise DeskError("stage allowance exhausted")
            if op=="seal":
                h=q.get("handover")
                if not isinstance(h,dict) or not isinstance(h.get("changes"),list) or not isinstance(h.get("evidence"),list):
                    raise DeskError("handover requires changes and evidence arrays")
            stage=s["stage"]
            self.db.execute("INSERT INTO actions VALUES(?,?,?,?,?,NULL,1)",(key,stage,op,digest,raw))
        try:
            if op=="query-ops":result=self.query(stage,q)
            elif op=="review-board":result=self.review(stage,q.get("rfc"))
            elif op=="stage-deploy":result=deploy(stage,key)
            else:result=seal(stage,key,q["handover"])
            reply={"ok":True,**result}
        except DeskError as exc:
            reply={"ok":False,"message":str(exc)}
        except Exception:
            # Keep failed external work visible to the controller. Avoid leaking private paths.
            with self.transaction():
                self.db.execute("UPDATE actions SET counted=0,result=? WHERE nonce=?",
                    (json.dumps({"ok":False,"message":"host operation failed; allowance restored"}),key))
            raise
        with self.transaction():
            if op=="seal" and reply["ok"]:
                self.db.execute("INSERT INTO seals VALUES(?,?,?,?,?)",
                    (stage,result["source_sha"],result["deployment_sha"],result["image"],json.dumps(q["handover"])))
                self.db.execute("UPDATE phase SET sealed=1 WHERE stage=?",(stage,))
            self.db.execute("UPDATE actions SET result=?,counted=? WHERE nonce=?",
                (json.dumps(reply),int(reply["ok"] or op!="seal"),key))
        return reply
