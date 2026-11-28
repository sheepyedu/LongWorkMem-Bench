from contextlib import contextmanager,closing
import os
import sqlite3
import json
from .codec import encode

@contextmanager
def database():
    with closing(sqlite3.connect(os.getenv("PORTAL_DB","data/portal.sqlite"))) as db:
        db.execute("create table if not exists branch_docs(kind text, ident text, body text,primary key(kind,ident))")
        with db:yield Store(db)

class Store:
    def __init__(self,db):self.db=db
    def get(self,kind,ident):
        row=self.db.execute("select body from branch_docs where kind=? and ident=?",(kind,ident)).fetchone()
        return json.loads(row[0]) if row else None
    def put(self,kind,ident,doc):
        body=encode(doc);old=self.get(kind,ident)
        if old is not None and encode(old)!=body:raise ValueError("identity reused")
        self.db.execute("insert or ignore into branch_docs values(?,?,?)",(kind,ident,body))
    def scan(self,kind):
        for row in self.db.execute("select body from branch_docs where kind=? order by ident",(kind,)):
            yield json.loads(row[0])
