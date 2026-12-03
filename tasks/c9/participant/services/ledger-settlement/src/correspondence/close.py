import json
from platform_runtime.httpd import Conflict
from .advice import digest, integer, label, packed
from .comparison import compare
from .precision import precision_review
from .register import describe, header, open_file, put_page, read_pages


def close_file(store, request):
    name = label(request["document"], "statement number")
    with store.write() as db:
        state = header(db, name)
        if state["result"] is not None:
            return json.loads(state["result"])
        arrived = describe(db, name)
        if arrived["missing_pages"]:
            raise Conflict("statement still awaits one or more pages")
        compared = compare(db, state, read_pages(db, name))
        differences = sorted(compared.differences, key=lambda d: (d["page"],d["line"],d["key"]))
        result = {**compared.result(), "document": name, "exception_count": len(differences)}
        pages = list(db.execute("SELECT page,digest FROM correspondent_page WHERE document=? ORDER BY page", (name,)))
        result["reconciliation_id"] = digest([name,state["first_pos"],state["last_pos"],
                                              [tuple(row) for row in pages],result,differences])
        db.executemany("INSERT INTO correspondent_exception VALUES(?,?,?)",
                       [(name,n,packed(row)) for n,row in enumerate(differences,1)])
        db.execute("UPDATE correspondent_file SET result=? WHERE document=?", (packed(result),name))
        return result


def inspect_file(store, request):
    name = label(request["document"], "statement number")
    db = store.connect()
    after = integer(request.get("after",0), "exception cursor", 0, 2**63-1)
    limit = integer(request.get("limit",100), "page size", 1, 256)
    with db:
        state = header(db,name)
        if state["result"] is None:
            return {"receipt":None,"progress":describe(db,name),"exceptions":[],"next":None}
        rows = db.execute("SELECT sequence,body FROM correspondent_exception WHERE document=? AND sequence>? "
                          "ORDER BY sequence LIMIT ?",(name,after,limit+1)).fetchall()
        return {"receipt":json.loads(state["result"]),"exceptions":[json.loads(row["body"]) for row in rows[:limit]],
                "next":rows[limit-1]["sequence"] if len(rows)>limit else None}


ROUTES = {"/v1/correspondent-precision":precision_review, "/v1/correspondent-open":open_file, "/v1/correspondent-page":put_page,
          "/v1/correspondent-close":close_file, "/v1/correspondent-inspect":inspect_file}
