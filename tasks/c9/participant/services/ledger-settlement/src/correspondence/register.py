import json
from platform_runtime.httpd import Conflict
from .advice import Advice, Envelope, digest, integer, label, packed


from .directory import header


def open_file(store, request):
    env = Envelope.read(request)
    with store.write() as db:
        row = db.execute("SELECT * FROM correspondent_file WHERE document=?", (env.document,)).fetchone()
        bounds = (env.first, env.last, env.pages)
        if row is None:
            tip = db.execute("SELECT max(position) FROM journal").fetchone()[0]
            if tip is None or env.last > tip:
                raise Conflict("the closing interval extends beyond the journal")
            db.execute("INSERT INTO correspondent_file(document,first_pos,last_pos,pages) VALUES(?,?,?,?)",
                       (env.document, *bounds))
        elif (row["first_pos"], row["last_pos"], row["pages"]) != bounds:
            raise Conflict("statement already registered with other boundaries")
        return describe(db, env.document)


def describe(db, name):
    row = header(db, name)
    received = {r[0] for r in db.execute("SELECT page FROM correspondent_page WHERE document=?", (name,))}
    return {"document": name, "bounds": [row["first_pos"],row["last_pos"]], "pages": row["pages"],
            "missing_pages": [n for n in range(1, row["pages"]+1) if n not in received],
            "closed": row["result"] is not None}


def put_page(store, request):
    name = label(request["document"], "statement number")
    records = request["entries"]
    if not isinstance(records, list) or len(records) > 256:
        raise ValueError("provide at most 256 records per page")
    entries = [Advice.read(record).as_dict() for record in records]
    page_digest = digest(entries)
    with store.write() as db:
        row = header(db, name)
        page = integer(request["page"], "page", 1, row["pages"])
        prior = db.execute("SELECT digest FROM correspondent_page WHERE document=? AND page=?",
                           (name, page)).fetchone()
        if prior is not None:
            if prior[0] != page_digest:
                raise Conflict("received different contents for the same page")
        else:
            if row["result"] is not None:
                raise Conflict("cannot extend a closed statement")
            db.execute("INSERT INTO correspondent_page VALUES(?,?,?,?)", (name, page, page_digest, packed(entries)))
        return {"document": name, "page": page, "digest": page_digest, "entries": len(entries)}


def read_pages(db, name):
    rows = db.execute("SELECT page,digest,contents FROM correspondent_page WHERE document=? ORDER BY page",
                      (name,))
    for page, signature, contents in rows:
        records = json.loads(contents)
        if digest(records) != signature:
            raise RuntimeError("archived correspondent page changed")
        for ordinal, record in enumerate(records, 1):
            yield (page, ordinal), record
