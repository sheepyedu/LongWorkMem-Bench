"""Issue and replay a month-on-month comparison against the two original closing statements."""
from hashlib import sha256
import json
from attribution.scope import name
from platform_runtime.httpd import Conflict
from .effects import compare,summarize
from .population import IssuedPeriod


from .comparison_seal import pack, digest


def create(db,identity,scope):
    first=IssuedPeriod.load(db,scope["earlier"],scope["grain"])
    last=IssuedPeriod.load(db,scope["later"],scope["grain"])
    first.can_compare(last)
    cells=sorted(first.groups.keys()|last.groups.keys())
    rows=[{**key.wire(),**compare(first.groups.get(key),last.groups.get(key))} for key in cells]
    totals,groups=summarize(rows)
    statement={"comparison":identity,**scope,"account":first.receipt["account"],
               "earlier_basis":first.receipt["journal_proof"],"later_basis":last.receipt["journal_proof"],
               "change":totals.as_dict(),"effects":groups,"cells":len(rows),"details":digest(rows)}
    statement["seal"]=digest(statement)
    return statement,rows


def issue(store,data):
    identity=name(data["comparison"])
    scope={"earlier":name(data["earlier"]),"later":name(data["later"]),"grain":data.get("grain","market")}
    if scope["grain"] not in ("market","market-and-basis"):
        raise ValueError("unsupported market comparison grouping")
    descriptor=pack(scope)
    with store.write() as db:
        old=db.execute("SELECT scope,receipt FROM comparison_register WHERE name=?",(identity,)).fetchone()
        if old:
            if descriptor!=old[0]:raise Conflict("comparison was already issued on different statements")
            return json.loads(old[1])
        statement,rows=create(db,identity,scope)
        db.execute("INSERT INTO comparison_register VALUES(?,?,?)",(identity,descriptor,pack(statement)))
        db.executemany("INSERT INTO comparison_market VALUES(?,?,?)",
                       ((identity,n,pack(row)) for n,row in enumerate(rows,1)))
        return statement


def archived(db,identity):
    old=db.execute("SELECT scope,receipt FROM comparison_register WHERE name=?",(identity,)).fetchone()
    if not old:
        raise ValueError("unknown issued comparison")
    return json.loads(old[0]),json.loads(old[1])


def detail(store,data):
    db=store.connect()
    identity=name(data["comparison"])
    offset=data.get("after",0)
    limit=data.get("limit",64)
    if type(offset) is not int or not 0<=offset<=2**63-1 or type(limit) is not int or not 1<=limit<=250:
        raise ValueError("invalid market comparison cursor")
    _,receipt=archived(db,identity)
    page=db.execute("SELECT ordinal,body FROM comparison_market WHERE name=? AND ordinal>? ORDER BY ordinal LIMIT ?",
                    (identity,offset,limit+1)).fetchall()
    return {"comparison":identity,"seal":receipt["seal"],"rows":[json.loads(raw) for _,raw in page[:limit]],
            "next":page[limit-1][0] if len(page)>limit else None}


def reproduce(store,data):
    db=store.connect()
    identity=name(data["comparison"])
    db.execute("BEGIN")
    try:
        scope,original=archived(db,identity)
        receipt,rows=create(db,identity,scope)
        filed=[json.loads(row[0]) for row in db.execute("SELECT body FROM comparison_market WHERE name=? ORDER BY ordinal",(identity,))]
        return {"comparison":identity,"original":original["seal"],"reproduced":receipt["seal"],
                "balanced":receipt==original and filed==rows}
    finally:
        db.rollback()


ROUTES={"/v1/attribute-change":issue,"/v1/comparison-markets":detail,"/v1/comparison-reproduce":reproduce}
