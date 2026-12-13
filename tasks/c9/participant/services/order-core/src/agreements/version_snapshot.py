import json
from hashlib import sha256
from .lines import Entitlement


def digest(data):
    raw=json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return sha256(raw).hexdigest()


def current(db,key):
    row=db.execute("SELECT max(revision) FROM signed_editions WHERE merchant=? AND booking=?",(key.merchant,key.booking)).fetchone()
    return row[0]


def snapshot(db,key,revision):
    row=db.execute("SELECT * FROM signed_editions WHERE merchant=? AND booking=? AND revision=?",
                   (key.merchant,key.booking,revision)).fetchone()
    if row is None:raise ValueError("booking revision unavailable")
    lines=json.loads(row["lines"])
    return {k:Entitlement(**v) for k,v in lines.items()},row["authority"]
