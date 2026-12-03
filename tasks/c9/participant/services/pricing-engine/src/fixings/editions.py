"""Bind the executed fixing to its original tape, even if older dealer bulletins arrive later."""
import json
from fractions import Fraction
from platform_runtime.httpd import Conflict
from publication.terms import text,integral,pack
from .auction import Cut,calculate
from .feed import fingerprint,file_batch


from .filing_selection import original, latest_filing


def adopt(store,data):
    name=text(data["fixing"],"fixing identifier")
    cut=Cut.read(data)
    with store.write() as db:
        exists=db.execute("SELECT 1 FROM venue_fixing WHERE name=?",(name,)).fetchone()
        if exists:
            row,receipt=original(db,name)
            if receipt["cut"]!=cut.wire():
                raise Conflict("an adopted fixing cannot change its valuation terms")
            return {**receipt,"seal":row["seal"]}
        through=latest_filing(db)
        values,participants=calculate(db,cut,through)
        receipt={"fixing":name,"through_filing":through,"cut":cut.wire(),"price":values,
                 "population":fingerprint(participants),"dealer_count":len(participants)}
        seal=fingerprint(receipt)
        db.execute("INSERT INTO venue_fixing VALUES(?,?,?)",(name,seal,pack(receipt)))
        db.executemany("INSERT INTO fixing_dealer VALUES(?,?,?)",
                       ((name,n,pack(v)) for n,v in enumerate(participants,1)))
    return {**receipt,"seal":seal}


def detail(store,data):
    db=store.connect()
    name=text(data["fixing"],"fixing identifier")
    after=integral(data.get("after",0),"dealer cursor",0,2**62)
    limit=integral(data.get("limit",64),"dealer page size",1,256)
    row,receipt=original(db,name)
    rows=db.execute("SELECT ordinal,body FROM fixing_dealer WHERE name=? AND ordinal>? ORDER BY ordinal LIMIT ?",
                    (name,after,limit+1)).fetchall()
    return {"seal":row["seal"],"fixing":receipt["fixing"],"dealers":[json.loads(v["body"]) for v in rows[:limit]],
            "next":rows[limit-1]["ordinal"] if len(rows)>limit else None}


def reproduce(store,data):
    db=store.connect()
    db.execute("BEGIN")
    try:
        name=text(data["fixing"],"fixing identifier")
        row,receipt=original(db,name)
        values,members=calculate(db,Cut.read(receipt["cut"]),receipt["through_filing"])
        recorded=[json.loads(v[0]) for v in db.execute("SELECT body FROM fixing_dealer WHERE name=? ORDER BY ordinal",(name,))]
        return {"fixing":name,"seal":row["seal"],"verified":(receipt["price"]==values and
                len(members)==receipt["dealer_count"] and fingerprint(members)==receipt["population"] and members==recorded)}
    finally:db.rollback()


def verify_tariff(db,circular,bindings):
    issued={}
    for currency,seal in bindings.items():
        if not isinstance(seal,str):raise ValueError("the circular requires an adopted fixing receipt")
        item=db.execute("SELECT name FROM venue_fixing WHERE seal=?",(seal,)).fetchone()
        if item is None:raise ValueError("unknown rate source on the circular")
        _,receipt=original(db,item["name"])
        cut=receipt["cut"]
        if cut["known_by"]>circular.issued_at or (cut["base"],cut["counter"])!=(currency,"EUR"):
            raise Conflict("fixing scope or time is outside the proposed circular")
        price=receipt["price"]
        terms=[term for term in circular.terms if term.currency==currency]
        if not terms or any(Fraction(t.numerator,t.denominator)!=Fraction(price["numerator"],price["denominator"]) for t in terms):
            raise Conflict("published rate differs from the adopted dealer fixing")
        issued[currency]=seal
    return issued


ROUTES={"/v1/dealer-prints":file_batch,"/v1/adopt-fixing":adopt,"/v1/fixing-dealers":detail,
        "/v1/reproduce-fixing":reproduce}
