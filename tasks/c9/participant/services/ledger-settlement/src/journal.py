from hashlib import sha256
import json
from platform_runtime.httpd import Conflict
from adjustments.bridge import attach


def append(store, packet):
    canonical = json.dumps(packet,sort_keys=True,separators=(",",":")).encode()
    fingerprint = sha256(canonical).hexdigest()
    q = packet["quote"]
    kind = packet["kind"]
    if kind not in ("confirm","reverse"):
        raise ValueError("unrecognized journal movement")
    gross,fee = q["gross_atoms"],q["fee_atoms"]
    if type(gross) is not int or type(fee) is not int or not 0<=fee<=gross:
        raise ValueError("invalid settlement legs")
    sign = -1 if kind=="reverse" else 1
    with store.write() as db:
        ref = packet["journal_ref"]
        previous = db.execute("SELECT position,wire_fingerprint FROM journal WHERE journal_ref=?", (ref,)).fetchone()
        if previous:
            if previous["wire_fingerprint"]!=fingerprint:
                raise Conflict("journal identity reused with altered terms")
            return {"position":previous["position"], "journal_ref":ref}
        attach(db, packet)
        fields = (ref,packet["booking_ref"],packet["cohort"],packet["region"],packet["effective_at"],
                  packet["posted_at"],kind,sign*gross,sign*fee,q["rate_origin"],packet["source_position"],fingerprint)
        pos = db.execute("INSERT INTO journal(journal_ref,booking_ref,cohort,region,effective_at,"
                         "posted_at,kind,gross_atoms,fee_atoms,authority,source_position,wire_fingerprint)"
                         " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", fields).lastrowid
        db.executemany("INSERT INTO legs VALUES(?,?,?)",
                       [(pos,"clearing",sign*gross),(pos,"merchant",-sign*(gross-fee)),(pos,"commission",-sign*fee)])
        db.execute("INSERT INTO outbox(position) VALUES(?)",(pos,))
    return {"position":pos, "journal_ref":ref}


def changes(store, r):
    limit = r.get("limit",256)
    if type(limit) is not int or not 1<=limit<=1024:
        raise ValueError("invalid page size")
    rows = store.connect().execute("SELECT * FROM journal WHERE position>? ORDER BY position LIMIT ?",(r["after"],limit))
    return {"entries":[dict(row) for row in rows]}


def trial_balance(store,r):
    rows=store.connect().execute("SELECT l.account,SUM(l.signed_atoms) AS amount FROM legs l "
        "JOIN journal j ON j.position=l.position WHERE j.cohort=? AND j.effective_at>=? AND j.effective_at<? GROUP BY l.account",
        (r["cohort"], r["from"],r["until"]))
    return {"accounts":{row["account"]:row["amount"] for row in rows}}


def signed_receipt(store, r):
    entry=store.connect().execute("SELECT o.partner_delivered,o.partner_receipt,j.source_position "
        "FROM outbox o JOIN journal j ON o.position=j.position WHERE j.journal_ref=?",
        (r["journal_ref"],)).fetchone()
    return {"found":bool(entry),"signed":bool(entry and entry["partner_delivered"]),
            "receipt":entry["partner_receipt"] if entry else None}
