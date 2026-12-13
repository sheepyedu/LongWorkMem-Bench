"""Persistent settlement dispatcher. The reference consumes the same public business requests as participants."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from . import integration
from .money import levy, split, units
from .wire import canonical, envelope

SCHEMA="""
CREATE TABLE IF NOT EXISTS orders(
 tenant TEXT, merchant TEXT, reference TEXT, kind TEXT, instant INTEGER, currency TEXT,
 gross INTEGER, tax INTEGER, parts TEXT, receipt TEXT, PRIMARY KEY(tenant,reference));
CREATE TABLE IF NOT EXISTS audit(tenant TEXT, reference TEXT, intake TEXT, units INTEGER,
 PRIMARY KEY(tenant,reference));
CREATE TABLE IF NOT EXISTS tariff(tenant TEXT, currency TEXT, starts INTEGER, bps INTEGER,
 PRIMARY KEY(tenant,currency,starts));
CREATE TABLE IF NOT EXISTS waivers(tenant TEXT, merchant TEXT, starts INTEGER, ends INTEGER,
 PRIMARY KEY(tenant,merchant,starts));
CREATE TABLE IF NOT EXISTS limits(tenant TEXT, pool TEXT, available INTEGER,
 PRIMARY KEY(tenant,pool));
CREATE TABLE IF NOT EXISTS movements(tenant TEXT, operation TEXT, pool TEXT, amount INTEGER,
 PRIMARY KEY(tenant,operation));
CREATE TABLE IF NOT EXISTS counters(tenant TEXT,merchant TEXT,last INTEGER,
 PRIMARY KEY(tenant,merchant));
CREATE TABLE IF NOT EXISTS outbox(tenant TEXT,merchant TEXT,seq INTEGER, id TEXT, event TEXT,
 PRIMARY KEY(tenant,merchant,seq),UNIQUE(tenant,id));
"""


class Book:
    def __init__(self,location):
        self.db=sqlite3.connect(location,timeout=10,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        # The service promises restart/rollback recovery. WAL normal mode syncs at
        # checkpoint and retains committed transactions through a process crash.
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    @contextmanager
    def write(self):
        if self.db.in_transaction:
            self.db.execute("SAVEPOINT business_op")
            try:
                yield
            except BaseException:
                self.db.execute("ROLLBACK TO business_op")
                raise
            finally:self.db.execute("RELEASE business_op")
            return
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def rate(self,tenant,merchant,currency,t):
        waiver=self.db.execute("SELECT 1 FROM waivers WHERE tenant=? AND merchant=? AND starts<=? AND ?<ends",
                               (tenant,merchant,t,t)).fetchone()
        if waiver:return 0
        row=self.db.execute("SELECT bps FROM tariff WHERE tenant=? AND currency=? AND starts<=? ORDER BY starts DESC LIMIT 1",
                            (tenant,currency,t)).fetchone()
        return row[0] if row else 250

    def post(self,request):
        tenant,merchant,ref,t=(request[k] for k in ("tenant","merchant","reference","at"))
        ref=integration.replay_identity(request)
        with self.write():
            old=self.db.execute("SELECT receipt FROM orders WHERE tenant=? AND reference=?",(tenant,ref)).fetchone()
            if old:return json.loads(old[0])
            gross=units(integration.accounting_amount(request["amount"]),request.get("fx","1"))
            kind=request["kind"]
            if kind not in ("sale","refund"):raise ValueError("unknown accounting kind")
            if gross<0:raise ValueError("supply an unsigned source amount and an explicit kind")
            if kind=="refund":gross=-gross
            ccy=request["currency"]
            bps=integration.choose_rate(request.get("commission_bps"),self.rate(tenant,merchant,ccy,t))
            tax=levy(gross,bps);shares=split(gross-tax,request["shares"])
            row=self.db.execute("SELECT last FROM counters WHERE tenant=? AND merchant=?",(tenant,merchant)).fetchone()
            seq=(row[0] if row else 0)+1
            self.db.execute("INSERT INTO counters VALUES(?,?,?) ON CONFLICT(tenant,merchant) DO UPDATE SET last=excluded.last",
                            (tenant,merchant,seq))
            event={"tenant":tenant,"merchant":merchant,"reference":ref,"sequence":seq,
                   "gross":gross,"commission":tax,"currency":ccy,"extensions":integration.carry_extensions(request)}
            signed=envelope(event,b"civil-fixture-contract-v1")
            receipt={"gross":gross,"commission":tax,"parts":shares,"event":signed}
            self.db.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (tenant,merchant,ref,kind,t,ccy,gross,tax,canonical(shares).decode(),canonical(receipt).decode()))
            if integration.needs_audit(gross,request["intake"]):
                self.db.execute("INSERT INTO audit VALUES(?,?,?,?)",(tenant,ref,request["intake"],gross))
            self.db.execute("INSERT INTO outbox VALUES(?,?,?,?,?)",(tenant,merchant,seq,ref,canonical(signed).decode()))
            return receipt

    def allocation(self,r):
        tenant,pool,operation,delta=(r[k] for k in ("tenant","pool","operation","amount_units"))
        with self.write():
            old=self.db.execute("SELECT amount FROM movements WHERE tenant=? AND operation=?",(tenant,operation)).fetchone()
            if old:return {"accepted":True,"amount_units":old[0]}
            row=self.db.execute("SELECT available FROM limits WHERE tenant=? AND pool=?",(tenant,pool)).fetchone()
            if not row or row[0]-delta<0:return {"accepted":False}
            self.db.execute("UPDATE limits SET available=available-? WHERE tenant=? AND pool=?",(delta,tenant,pool))
            self.db.execute("INSERT INTO movements VALUES(?,?,?,?)",(tenant,operation,pool,delta))
            return {"accepted":True,"amount_units":delta}

    def report(self,r):
        rows=self.db.execute("SELECT currency,sum(gross),sum(tax),count(*) FROM orders WHERE tenant=? AND instant>=? AND instant<? GROUP BY currency ORDER BY currency",
                             (r["tenant"],r["from"],r["until"]))
        return [{"currency":a,"gross":b,"commission":c,"entries":d} for a,b,c,d in rows]

    def dispatch(self,r):
        op=r["op"]
        if op=="project":
            from .extensions import project
            if "rows" in r:
                return project(r["endpoint"],r["rows"])
            query=r["ledger_query"]
            records=self.db.execute("SELECT merchant,reference,instant,currency,gross,tax,receipt FROM orders "
                "WHERE tenant=? AND instant>=? AND instant<? ORDER BY instant, reference",
                (query["tenant"],query["from"],query["until"]))
            rows=[]
            for rec in records:
                saved=json.loads(rec["receipt"])["event"]["payload"]["extensions"]
                row=dict(saved.get("dimensions",{}))
                row.update(merchant=rec["merchant"],reference=rec["reference"],at=rec["instant"],
                           currency=rec["currency"],gross=rec["gross"],commission=rec["tax"],tenant=query["tenant"])
                rows.append(row)
            return project(r["endpoint"],rows)
        if op=="propose":return integration.proposal(r)
        if op=="partition":return integration.partition(r)
        if op=="export_fee":return integration.export_basis(r["receipt"])
        if op=="post":return self.post(r)
        if op=="allocate":return self.allocation(r)
        if op=="report":return self.report(r)
        if op=="callback":
            return integration.callback_order([json.loads(v[0]) for v in self.db.execute("SELECT event FROM outbox WHERE tenant=? AND merchant=? AND seq>? ORDER BY seq LIMIT ?",
                    (r["tenant"],r["merchant"],r["after"],r.get("limit",256)))])
        if op=="audit":
            return [dict(v) for v in self.db.execute("SELECT * FROM audit WHERE tenant=? ORDER BY reference",(r["tenant"],))]
        if op=="rate":return self.rate(r["tenant"],r["merchant"],r["currency"],r["at"])
        if op=="balance":
            v=self.db.execute("SELECT available FROM limits WHERE tenant=? AND pool=?",(r["tenant"],r["pool"])).fetchone()
            return None if not v else v[0]
        with self.write():
            if op=="set_tariff":self.db.execute("INSERT OR REPLACE INTO tariff VALUES(?,?,?,?)",(r['tenant'],r['currency'],r['from'],r['bps']))
            elif op=="set_waiver":self.db.execute("INSERT OR REPLACE INTO waivers VALUES(?,?,?,?)",(r['tenant'],r['merchant'],r['from'],r['until']))
            elif op=="set_limit":self.db.execute("INSERT OR REPLACE INTO limits VALUES(?,?,?)",(r['tenant'],r['pool'],r['available']))
            else:raise ValueError("unknown operation")
        return {"accepted":True}
