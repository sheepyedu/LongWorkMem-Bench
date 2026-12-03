"""Book one cash file atomically without issuing new folios for already filed vouchers."""
from hashlib import sha256
import json
import sqlite3

from adjustments.bridge import attach
from platform_runtime.httpd import Conflict


COLUMNS=("journal_ref","booking_ref","cohort","region","effective_at","posted_at","kind",
         "gross_atoms","fee_atoms","authority","source_position","wire_fingerprint")


def groups(values,size):
    for start in range(0,len(values),size):
        yield values[start:start+size]


def file_entries(db, prefix, rows, width, suffix=""):
    size=max(1,min(256,db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)//width))
    slots="("+",".join(["?"]*width)+")"
    keys=[]
    for part in groups(rows,size):
        query=prefix+",".join([slots]*len(part))+suffix
        reply=db.execute(query,[value for row in part for value in row])
        if reply.description:
            keys.extend(reply.fetchall())
    return keys


def posting(packet):
    quote=packet["quote"]
    gross,fee=quote["gross_atoms"],quote["fee_atoms"]
    kind=packet["kind"]
    if kind not in ("confirm","reverse") or type(gross) is not int or type(fee) is not int or not 0<=fee<=gross:
        raise ValueError("invalid cash line")
    signed=1 if kind=="confirm" else -1
    fingerprint=sha256(json.dumps(packet,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return (packet["journal_ref"],packet["booking_ref"],packet["cohort"],packet["region"],
            packet["effective_at"],packet["posted_at"],kind,signed*gross,signed*fee,
            quote["rate_origin"],packet["source_position"],fingerprint)


def previous_positions(db,records):
    positions={}
    size=min(512,db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
    for refs in groups(list(records),size):
        slots=",".join(["?"]*len(refs))
        rows=db.execute(f"SELECT journal_ref,position,wire_fingerprint FROM journal WHERE journal_ref IN ({slots})",refs)
        for ref,pos,fingerprint in rows:
            if records[ref][-1]!=fingerprint:
                raise Conflict("changed journal identity")
            positions[ref]=pos
    return positions


def post_file(store,items):
    if not isinstance(items,list) or not 1<=len(items)<=1024:
        raise ValueError("invalid file size")
    records={}
    authorities={}
    for packet in items:
        row=posting(packet)
        ref=row[0]
        if ref in records and records[ref]!=row:
            raise Conflict("changed journal identity within a cash file")
        records[ref]=row
        if "claim_id" in packet:
            authorities[ref]=packet
    with store.write() as db:
        # The writer reservation covers this read and the subsequent inserts.
        # ON CONFLICT DO NOTHING would consume an AUTOINCREMENT folio on a replay.
        positions=previous_positions(db,records)
        new_rows=[row for ref,row in records.items() if ref not in positions]
        for row in new_rows:
            if row[0] in authorities:attach(db,authorities[row[0]])
        inserted=file_entries(db,"INSERT INTO journal("+",".join(COLUMNS)+") VALUES ",new_rows,len(COLUMNS),
                              " RETURNING journal_ref,position")
        positions.update(inserted)
        legs=[]
        for row in new_rows:
            pos=positions[row[0]]
            gross,fee=row[7:9]
            legs.extend([(pos,"clearing",gross),(pos,"commission",-fee),(pos,"merchant",fee-gross)])
        file_entries(db,"INSERT INTO legs(position,account,signed_atoms) VALUES ",legs,3)
        file_entries(db,"INSERT INTO outbox(position) VALUES ",[(pos,) for _,pos in inserted],1)
    return [{"position":positions[v["journal_ref"]],"journal_ref":v["journal_ref"]} for v in items]
