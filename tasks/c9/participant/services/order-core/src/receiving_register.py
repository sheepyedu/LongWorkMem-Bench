import json
from platform_runtime.httpd import Conflict


def _reserve_visit(store, terms):
    # Reserve a unique successor locally before presenting any handbacks to
    # the carrier. No transaction is held during a request to another owner.
    office,visit,previous=(terms[k] for k in ("office","visit","previous"))
    body=json.dumps(terms,sort_keys=True,separators=(",",":"))
    with store.write() as db:
        filed=db.execute("SELECT request,returns,receipt FROM office_visit WHERE office=? AND visit=?",
                         (office,visit)).fetchone()
        if filed:
            if filed["request"]!=body:raise Conflict("visit has different operating terms")
            return json.loads(filed["returns"]),json.loads(filed["receipt"]) if filed["receipt"] is not None else None
        following=db.execute("SELECT visit FROM office_visit WHERE office=? AND previous=?",
                             (office,previous)).fetchone()
        if following:raise Conflict("a different clerk already holds this return")
        returns=[]
        if previous:
            prior=db.execute("SELECT acknowledgements,receipt FROM office_visit WHERE office=? AND visit=?",
                             (office,previous)).fetchone()
            if not prior or prior["receipt"] is None:raise Conflict("earlier office visit is not complete")
            returns=json.loads(prior["acknowledgements"])
        db.execute("INSERT INTO office_visit(office,visit,previous,request,returns) VALUES(?,?,?,?,?)",
                   (office,visit,previous,body,json.dumps(returns,separators=(",",":"))))
        return returns,None
