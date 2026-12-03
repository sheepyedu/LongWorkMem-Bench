from hashlib import sha256
import json
from platform_runtime.httpd import Conflict
from .books import band
from .boundaries import Period
from .evidence import reconcile


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def issue(store,r):
    ticket=r["close_id"]
    if not isinstance(ticket,str) or not 1<=len(ticket)<=128:
        raise ValueError("invalid close identifier")
    period=Period.from_request(r)
    definition={"account":r["account"],"first_day":period.first,"end_day":period.until}
    with store.write() as db:
        existing=db.execute("SELECT definition,certificate FROM signed_close WHERE close_id=?",(ticket,)).fetchone()
        if existing:
            if existing["definition"]!=canonical(definition):raise Conflict("close identity already used by another reporting scope")
            return json.loads(existing["certificate"])
        evidence=reconcile(db,definition)
        watermark=db.execute("SELECT mark FROM reader WHERE id=1").fetchone()[0]
        data={"close_id":ticket,"scope":definition,"watermark":watermark,"amounts":evidence["published"],
              "movement_digest":evidence["movement_digest"],"residual":evidence["difference"]}
        data["receipt"]=sha256(canonical(data).encode()).hexdigest()
        db.execute("INSERT INTO signed_close(close_id,definition,certificate) VALUES(?,?,?)",
                   (ticket,canonical(definition),canonical(data)))
        return data


def recover(store,r):
    row=store.connect().execute("SELECT certificate FROM signed_close WHERE close_id=?",(r["close_id"],)).fetchone()
    return {"found":bool(row),"certificate":json.loads(row[0]) if row else None}


def compare_live(store,r):
    previous=recover(store,r)
    if not previous["found"]:raise ValueError("unknown prior close")
    old=previous["certificate"]
    current=reconcile(store.connect(),old["scope"])
    return {"close_id":old["close_id"],"old":old["amounts"],"current":current["published"],
            "same_movements":old["movement_digest"]==current["movement_digest"]}
