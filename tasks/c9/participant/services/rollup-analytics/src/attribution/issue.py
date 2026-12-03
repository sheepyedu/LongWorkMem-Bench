"""Freeze an account's market attribution against the reporting replica at issue time."""
import json
from platform_runtime.httpd import Conflict
from .scope import Scope,name
from .slices import Breakdown


def issue(store, request):
    statement = name(request["statement"])
    scope = Scope.parse(request)
    descriptor = scope.identity()
    with store.write() as db:
        prior = db.execute("SELECT scope,receipt FROM attributed_close WHERE statement=?", (statement,)).fetchone()
        if prior is not None:
            if descriptor != prior["scope"]:
                raise Conflict("statement already issued for another scope")
            return json.loads(prior["receipt"])
        summary = Breakdown()
        for posting in scope.postings(db):
            summary.add(posting)
        receipt = {"statement":statement,"account":scope.account,"period":[scope.period.first,scope.period.until],
                   "markets":list(scope.markets),**summary.summary()}
        db.execute("INSERT INTO attributed_close VALUES(?,?,?)", (statement,descriptor,json.dumps(receipt)))
        db.executemany("INSERT INTO attributed_bucket VALUES(?,?,?)",
                       ((statement,index,json.dumps(row)) for index,row in enumerate(summary.rows(),1)))
        return receipt


def page(store, request):
    statement = name(request["statement"])
    offset = request.get("after",0)
    limit = request.get("limit",100)
    if type(offset) is not int or not 0<=offset<=2**63-1 or type(limit) is not int or not 1<=limit<=250:
        raise ValueError("invalid attribution page")
    db = store.connect()
    prior = db.execute("SELECT receipt FROM attributed_close WHERE statement=?",(statement,)).fetchone()
    if prior is None:
        raise ValueError("unknown statement")
    rows = db.execute("SELECT ordinal,body FROM attributed_bucket WHERE statement=? AND ordinal>? "
                      "ORDER BY ordinal LIMIT ?",(statement,offset,limit+1)).fetchall()
    return {"receipt":json.loads(prior["receipt"]),"rows":[json.loads(row["body"]) for row in rows[:limit]],
            "next":rows[limit-1]["ordinal"] if len(rows)>limit else None}


ROUTES={"/v1/attribute-period":issue,"/v1/attributed-page":page}
