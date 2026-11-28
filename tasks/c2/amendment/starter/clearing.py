import json
import os
from pathlib import Path
import sqlite3
import sys

import clearing_store as store
from clearing_batch import records,dispatch


def load(path):return json.loads(Path(path).read_text())


def main(db,op,args):
    if op=="ingest":store.post(db,load(args[0]));return
    if op=="owner":print(json.dumps(store.owner(db,args[0],args[1],int(args[2]))));return
    if op=="order":print(json.dumps(store.orders(db,int(args[1])).get(args[0])));return
    cases,direct=map(load,args[:2]);scope,dest=args[2:]
    if op=="history":
        qs=load(scope)
        known=max(q["asof"] for q in qs)
        idx={r["case"]:r for r,_ in records(db,cases,direct,known)}
        rows=[idx[q["case"]]|{"asof":q["asof"]} for q in qs]
    elif op=="emit":
        dispatch(records(db,cases,direct,int(scope)),Path(dest));return
    elif op=="plan":rows=[r for r,_ in records(db,cases,direct,int(scope))]
    else:raise ValueError(op)
    Path(dest).write_text(json.dumps(rows))


if __name__=="__main__":
    with sqlite3.connect(os.environ.get("PORTAL_DB","data/portal.sqlite")) as db:
        main(db,sys.argv[1],sys.argv[2:])
