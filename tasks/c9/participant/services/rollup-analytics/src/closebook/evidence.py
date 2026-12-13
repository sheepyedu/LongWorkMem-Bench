"""Trace an independently produced read-model amount back to its received movement identities."""
import json
from hashlib import sha256
from .boundaries import Period
from .measures import Measures


def eligible(db,account,period,after=0):
    # Historical database versions store a full carrier row in the inbox. Restrict the
    # predicate to the ledger's published fields so additional wire metadata does not alter proof.
    rows=db.execute("SELECT h.position,h.journal_ref,i.entry FROM handled h JOIN inbox i ON i.position=h.position "
                    "WHERE h.position>? ORDER BY h.position",(after,))
    for row in rows:
        item=json.loads(row["entry"])
        if item["cohort"]!=account or item["effective_at"]//86400 not in period.days():continue
        yield {"position":row["position"],"receipt":row["journal_ref"],"posted":item.get("posted_at"),
               "effective":item["effective_at"],"principal":item["gross_atoms"],"commission":item["fee_atoms"]}


def provenance(db,r):
    period=Period.from_request(r)
    limit=r.get("limit",64)
    after=r.get("after",0)
    if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=512:
        raise ValueError("invalid statement page")
    result=[]
    for row in eligible(db,r["account"],period,after):
        if len(result)==limit:
            return {"rows":result,"continuation":result[-1]["position"]}
        result.append(row)
    return {"rows":result,"continuation":None}


def reconcile(db,r):
    from .books import band
    period=Period.from_request(r)
    published=band(db,r["account"],period)
    independent=Measures()
    digest=sha256()
    for row in eligible(db,r["account"],period):
        independent+=Measures(row["principal"],row["commission"],1)
        digest.update(json.dumps(row,sort_keys=True,separators=(",",":")).encode()+b"\n")
    return {"published":published.as_dict(),"notified":independent.as_dict(),
            "difference":(published-independent).as_dict(),"movement_digest":digest.hexdigest()}
