import json
from .feed import fingerprint


def original(db,name):
    row=db.execute("SELECT * FROM venue_fixing WHERE name=?",(name,)).fetchone()
    if row is None:raise ValueError("unknown market fixing")
    receipt=json.loads(row["receipt"])
    if row["seal"]!=fingerprint(receipt):
        raise ValueError("stored fixing differs from the adopted receipt")
    return row,receipt


def latest_filing(db):
    return db.execute("SELECT coalesce(max(ordinal),0) FROM venue_print").fetchone()[0]
