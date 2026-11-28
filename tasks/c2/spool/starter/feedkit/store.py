import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from . import wire

DDL = (
    "create table if not exists transport(lane text, epoch integer, seq integer, body text, primary key(lane,epoch,seq))",
    "create table if not exists parts(bundle text, rev integer, slot text, value text, primary key(bundle,rev,slot))",
    "create table if not exists done(bundle text, rev integer, primary key(bundle,rev))",
)


@contextmanager
def connect(path):
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(path)) as db:
        for statement in DDL:
            db.execute(statement)
        yield db


class Inbox:
    def __init__(self, db):
        self.db = db

    def put(self, event):
        body = wire.canonical(event.record())
        marker = event.identity()
        found = self.db.execute("select body from transport where lane=? and epoch=? and seq=?", marker).fetchone()
        if found:
            if found[0] != body:
                raise ValueError("transport key reused")
            return
        self.db.execute("insert into transport values(?,?,?,?)", (*marker, body))
        self.db.execute("insert or replace into parts values(?,?,?,?)",
                        (event.bundle,event.rev,event.slot,wire.canonical(event.value)))

    def receive(self, records):
        for _, segment in wire.segments(records):
            with self.db:
                for event in segment:
                    self.put(event)

    def slots(self, bundle, rev):
        cur = self.db.execute("select slot,value from parts where bundle=? and rev<=? order by rev",
                              (bundle,rev))
        return {slot:json.loads(raw) for slot,raw in cur}

    def done(self, pair):
        return self.db.execute("select 1 from done where bundle=? and rev=?",pair).fetchone() is not None

    def mark(self, pairs):
        with self.db:
            self.db.executemany("insert or ignore into done values(?,?)", pairs)

    def status(self):
        return [dict(bundle=b, rev=r, count=n) for b,r,n in self.db.execute(
            "select bundle,rev,count(*) from parts group by bundle,rev order by bundle,rev")]
