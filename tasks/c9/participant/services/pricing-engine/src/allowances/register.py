"""An allowance changes prospectively. Previously signed lots retain their terms."""
import json
from platform_runtime.httpd import Conflict
from .agreement import Agreement, encode, seal


def adopt(store, request):
    terms=Agreement.read(request)
    body=terms.export()
    signature=seal(body)
    with store.write() as db:
        existing=db.execute("SELECT signature FROM allowance_agreement WHERE programme=? AND edition=?",
                            (terms.programme,terms.edition)).fetchone()
        if existing:
            if signature!=existing[0]:
                raise Conflict("this allowance edition already has different signed terms")
            return {"edition":terms.edition,"signature":signature}
        old=db.execute("SELECT edition,since,signature,denomination FROM allowance_agreement WHERE programme=? "
                       "ORDER BY edition DESC LIMIT 1",(terms.programme,)).fetchone()
        if old:
            if (terms.edition!=old["edition"]+1 or terms.since<=old["since"]
                    or terms.previous!=old["signature"] or terms.denomination!=old["denomination"]):
                raise Conflict("amendment does not continue the same allowance book")
        elif terms.edition!=1 or terms.previous is not None:
            raise Conflict("no preceding allowance book")
        db.execute("INSERT INTO allowance_agreement VALUES(?,?,?,?,?,?)",
                   (terms.programme,terms.edition,terms.since,terms.denomination,signature,encode(body)))
    return {"edition":terms.edition,"signature":signature}


def terms_at(db, programme, at):
    row=db.execute("SELECT signature,terms FROM allowance_agreement WHERE programme=? AND since<=? "
                   "ORDER BY since DESC LIMIT 1",(programme,at)).fetchone()
    if not row:
        raise ValueError("no signed agreement at the purchase date")
    data=json.loads(row["terms"])
    if seal(data)!=row["signature"]:
        raise Conflict("allowance book differs from the filed cover")
    return Agreement.read(data), row["signature"]


def existing(db, operation, request):
    row=db.execute("SELECT request,reply FROM allowance_entry WHERE operation=?", (operation,)).fetchone()
    if row is None:
        return None
    if row["request"]!=encode(request):
        raise Conflict("allowance operation already filed with different particulars")
    return json.loads(row["reply"])


def append(db, request, reply):
    sequence=db.execute("SELECT coalesce(max(filing),0)+1 FROM allowance_entry").fetchone()[0]
    reply={**reply,"filing":sequence}
    reply["seal"]=seal(reply)
    db.execute("INSERT INTO allowance_entry VALUES(?,?,?,?,?,?,?,?,?,?)",
               (sequence,request["operation"],request["programme"],request["owner"],request["lot"],
                request["event"],request["kind"],encode(request),reply["seal"],encode(reply)))
    return reply
