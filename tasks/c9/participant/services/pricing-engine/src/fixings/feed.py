"""Retain the dealer tape in arrival order and preserve the clock on each original quote."""
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
import re

from platform_runtime.httpd import Conflict
from publication.terms import integral, pack, stamp, text


from .quote_units import ccy, pair, fingerprint, Price, Print


def file_print(db,event):
    identity=fingerprint(event.record)
    known=db.execute("SELECT * FROM venue_print WHERE dealer=? AND instrument=? AND sequence=?",
                     (event.dealer,event.instrument,event.sequence)).fetchone()
    if known:
        if known["digest"]!=identity:
            raise Conflict("dealer wire sequence already identifies different terms")
        return {"filing":known["ordinal"],"digest":identity,"received_at":known["received"]}
    # Out-of-order arrival is ordinary. Dealer sequence and economic clocks must
    # nevertheless agree with both adjacent records, including a withdrawal.
    adjacent=(("sequence<?","DESC"),("sequence>?","ASC"))
    for comparison,direction in adjacent:
        row=db.execute("SELECT observed FROM venue_print WHERE dealer=? AND instrument=? AND "+comparison+
                       " ORDER BY sequence "+direction+" LIMIT 1",
                       (event.dealer,event.instrument,event.sequence)).fetchone()
        if row and ((direction=="DESC" and row[0]>event.observed) or
                    (direction=="ASC" and row[0]<event.observed)):
            raise Conflict("dealer timestamp inconsistent with its wire sequence")
    ordinal=db.execute("INSERT INTO venue_print(dealer,instrument,sequence,observed,received,digest,body) VALUES(?,?,?,?,?,?,?)",
                       (event.dealer,event.instrument,event.sequence,event.observed,event.received,identity,
                        pack(event.record))).lastrowid
    return {"filing":ordinal,"digest":identity,"received_at":event.received}


def file_batch(store,data):
    bodies=data["bulletins"]
    if not isinstance(bodies,list) or not 1<=len(bodies)<=256:
        raise ValueError("a dealing packet contains between one and 256 bulletins")
    parsed=[Print.parse(b) for b in bodies]
    with store.write() as db:
        return {"prints":[file_print(db,event) for event in parsed]}


def as_of(db,instrument,observed,received,last_filing):
    # The filing ordinal keeps a later backfill outside an already adopted edition,
    # independently of the arrival and market timestamps imported on that backfill.
    rows=db.execute("""SELECT dealer,digest,ordinal,body FROM
        (SELECT *,row_number() OVER(PARTITION BY dealer ORDER BY sequence DESC) AS rank
           FROM venue_print WHERE instrument=? AND observed<=? AND received<=? AND ordinal<=?)
        WHERE rank=1 ORDER BY dealer""",(instrument,observed,received,last_filing))
    for row in rows:
        record=json.loads(row["body"])
        if fingerprint(record)!=row["digest"]:
            raise ValueError("recorded dealer quote differs from its filed body")
        yield row["ordinal"],row["digest"],record
