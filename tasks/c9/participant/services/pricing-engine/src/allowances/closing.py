"""Freeze a commercial statement at a filing cutoff and a separate business date."""
import json
from platform_runtime.httpd import Conflict
from publication.original_circular import integral,text
from .agreement import encode,seal


def close(store, form):
    programme=text(form["programme"],"programme")
    owner=text(form["owner"],"merchant")
    identity=text(form["statement"],"statement number")
    first=integral(form["from"],"first event",0,2**62)
    end=integral(form["until"],"exclusive closing epoch",first+1,2**62)
    cut=integral(form["through_filing"],"filing cutoff",0,2**62)
    terms={"programme":programme,"owner":owner,"from":first,"until":end,"through_filing":cut}
    with store.write() as db:
        old=db.execute("SELECT scope,receipt FROM allowance_close WHERE statement=?",(identity,)).fetchone()
        if old:
            if old["scope"]!=encode(terms):
                raise Conflict("the signed allowance statement covers another period or cutoff")
            return json.loads(old["receipt"])
        top=db.execute("SELECT coalesce(max(filing),0) FROM allowance_entry").fetchone()[0]
        if cut>top:
            raise ValueError("filing cutoff extends beyond the submitted register")
        opening=[0,0];movements=[0,0];editions={};count=0
        journal=db.execute("SELECT filing,event,reply,signature FROM allowance_entry WHERE programme=? AND owner=? "
                           "AND filing<=? AND event<? ORDER BY event,filing",(programme,owner,cut,end))
        pages=[]
        for filing,event,body,signature in journal:
            entry=json.loads(body)
            if entry["seal"]!=signature or seal({k:v for k,v in entry.items() if k!="seal"})!=signature:
                raise Conflict("allowance entry differs from its filing receipt")
            dest=opening if event<first else movements
            dest[0]+=entry["principal"];dest[1]+=entry["allowance"]
            if event<first:continue
            count+=1
            band=editions.setdefault(entry["signed_terms"],[0,0,0])
            band[0]+=1;band[1]+=entry["principal"];band[2]+=entry["allowance"]
            pages.append((identity,count,filing,signature))
        receipt={"statement":identity,"scope":terms,"opening":opening,"movements":movements,
                 "closing":[a+b for a,b in zip(opening,movements,strict=True)],"entries":count,"editions":editions,
                 "entries_seal":seal([(filing,signature) for _,_,filing,signature in pages])}
        receipt["seal"]=seal(receipt)
        db.execute("INSERT INTO allowance_close VALUES(?,?,?)",(identity,encode(terms),encode(receipt)))
        db.executemany("INSERT INTO allowance_leaf VALUES(?,?,?,?)",pages)
        return receipt


def page(store,form):
    key=text(form["statement"],"statement number")
    after=integral(form.get("after",0),"page cursor",0,2**62)
    size=integral(form.get("limit",32),"page size",1,256)
    db=store.connect()
    cover=db.execute("SELECT receipt FROM allowance_close WHERE statement=?",(key,)).fetchone()
    if not cover:raise ValueError("unknown allowance statement")
    receipt=json.loads(cover[0])
    if after>receipt["entries"] or form.get("seal",receipt["seal"])!=receipt["seal"]:
        raise ValueError("cursor outside the named signed statement")
    rows=db.execute("SELECT l.ordinal,l.signature,e.reply FROM allowance_leaf l JOIN allowance_entry e "
                    "ON l.filing=e.filing WHERE l.statement=? AND l.ordinal>? ORDER BY l.ordinal LIMIT ?",(key,after,size))
    entries=[]
    for position,signature,body in rows:
        item=json.loads(body)
        if position!=after+len(entries)+1 or item["seal"]!=signature:
            raise Conflict("statement leaf differs from original receipt")
        entries.append(item)
    end=after+len(entries)
    if end<receipt["entries"] and not entries:raise Conflict("incomplete allowance archive")
    return {"seal":receipt["seal"],"entries":entries,"next":end if end<receipt["entries"] else None}
