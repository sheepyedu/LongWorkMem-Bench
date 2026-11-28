import json
from collections import ChainMap
from itertools import groupby
from operator import itemgetter

import relay

def post(db,sheet):
    db.execute("create table if not exists clr_journal (seq integer primary key, tag text unique, known integer, kind text, body text)")
    raw=json.dumps(sheet,sort_keys=True)
    exists=db.execute("select body from clr_journal where tag=?",(sheet["id"],)).fetchone()
    if exists:return
    with db:
        db.execute("insert into clr_journal(tag,known,kind,body) values(?,?,?,?)",
                   (sheet["id"],sheet["known"],sheet["kind"],raw))
    if sheet["kind"]=="register":relay.sync(db,sheet["entries"])

def versions(db,kind,known):
    cur=db.execute("select body from clr_journal where kind=? and known<=? order by seq",
                   (kind,known))
    return (json.loads(row[0]) for row in cur)

def owner(db,address,sent,known):
    return relay.resolve(db,address,sent)

def orders(db,known):
    rows=(row for sheet in versions(db,"orders",known) for row in sheet["entries"])
    return {k:dict(ChainMap(*group)) for k,group in groupby(sorted(rows,key=itemgetter("case")),key=itemgetter("case"))}
