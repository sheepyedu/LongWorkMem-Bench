"""Recreate a signed clearing election and locate the legs affecting a historic voucher."""
import json
from correspondence.advice import digest, integer, label
from .election import apportion, sign
from .open_items import eligible,read_document
from .treaties import Route, issue


def summary(db, name):
    row=db.execute("SELECT summary FROM setoff_election WHERE name=?", (name,)).fetchone()
    if row is None:raise ValueError("unknown setoff election")
    return json.loads(row[0])


def details(store,data):
    name=label(data["election"],"setoff election")
    after=integer(data.get("after",0),"receipt cursor",0,2**63-1)
    limit=integer(data.get("limit",64),"receipt page",1,256)
    db=store.connect()
    signed=summary(db,name)
    page=db.execute("SELECT ordinal,body FROM setoff_entry WHERE election=? AND ordinal>? ORDER BY ordinal LIMIT ?",
                    (name,after,limit+1)).fetchall()
    return {"election":name,"seal":signed["seal"],"rows":[{"ordinal":r[0],**json.loads(r[1])} for r in page[:limit]],
            "next":page[limit-1][0] if len(page)>limit else None}


def trace(store,data):
    name=label(data["election"],"setoff election")
    key=label(data["voucher"],"cash voucher")
    db=store.connect()
    db.execute("BEGIN")
    try:
        original=summary(db,name)
        statement,items=read_document(db,original["document"])
        item=next((v for v in eligible(items,original["tender"]) if v.key==key),None)
        if item is None:raise ValueError("voucher is outside the signed tender")
        records=db.execute("SELECT ordinal,body FROM setoff_entry WHERE election=? AND "
                           "(json_extract(body,'$.debit')=? OR json_extract(body,'$.credit')=? OR json_extract(body,'$.voucher')=?) "
                           "ORDER BY ordinal",(name,key,key,key))
        rows=[{"ordinal":r[0],**json.loads(r[1])} for r in records]
        used=sum(v["amount"] for v in rows if v["kind"]=="setoff")
        unpaid=sum(v["amount"] for v in rows if v["kind"]=="remainder")
        signed=used if item.due>=0 else -used
        return {"voucher":key,"face_minor":item.due,"settled_minor":signed,"residual_minor":unpaid,
                "balanced":signed+unpaid==item.due,"statement_receipt":statement,
                "authority":original["authority"],"transactions":rows}
    finally:db.rollback()


def reproduce(store,data):
    name=label(data["election"],"setoff election")
    db=store.connect()
    db.execute("BEGIN")
    try:
        signed=summary(db,name)
        statement,items=read_document(db,signed["document"])
        raw=db.execute("SELECT body FROM setoff_terms WHERE seal=?",(signed["authority"],)).fetchone()
        if raw is None:raise ValueError("executed setoff mandate unavailable")
        contract=json.loads(raw[0])
        amounts,matches,residual=apportion(eligible(items,signed["tender"]),[Route.read(v) for v in contract["routes"]])
        replay=[{"kind":"setoff",**v} for v in matches]+[
            {"kind":"remainder","voucher":k,"amount":n} for k,n in sorted(residual.items())]
        filed=[json.loads(v[0]) for v in db.execute("SELECT body FROM setoff_entry WHERE election=? ORDER BY ordinal",(name,))]
        proves={"statement":statement==signed["statement_receipt"],"terms":digest(contract)==signed["authority"],
                "allocations":filed==replay and digest(replay)==signed["detail_seal"],"balances":amounts==signed["amounts"]}
        return {"election":name,"seal":signed["seal"],"reproduced":all(proves.values()),"checks":proves}
    finally:db.rollback()


ROUTES={"/v1/setoff-schedule":issue,"/v1/setoff-election":sign,"/v1/setoff-details":details,
        "/v1/setoff-voucher":trace,"/v1/setoff-reproduce":reproduce}
