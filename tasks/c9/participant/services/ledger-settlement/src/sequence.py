from folio_digest import _imprint, _book_id

def cancel_slot(store,r):
    ref=r["reference"]
    with store.write() as db:
        previous=db.execute("SELECT position FROM cancelled_slot WHERE external_ref=?",(ref,)).fetchone()
        if previous is not None:return {"released_slot":previous[0]}
        cursor=db.execute("SELECT seq FROM sqlite_sequence WHERE name='journal'").fetchone()
        next_pos=(cursor[0] if cursor else 0)+1
        if cursor:
            db.execute("UPDATE sqlite_sequence SET seq=? WHERE name='journal'",(next_pos,))
        else:
            db.execute("INSERT INTO sqlite_sequence VALUES('journal',?)",(next_pos,))
        db.execute("INSERT INTO cancelled_slot VALUES(?,?)",(ref,next_pos))
    return {"released_slot":next_pos}


def _original(value):
    import json
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _leaves(db, first, last):
    # A number can belong to a monetary entry or a returned stationery stub.
    # journal.position and cancelled_slot.position use one allocator.
    return db.execute("""
        SELECT position, 'posting' AS form, journal_ref AS reference, booking_ref AS customer_slip,
               cohort AS account, effective_at AS value_time, gross_atoms AS principal,
               fee_atoms AS commission, authority AS terms
          FROM journal WHERE position BETWEEN ? AND ?
        UNION ALL
        SELECT position, 'stub', external_ref, NULL, NULL, NULL, NULL, NULL, NULL
          FROM cancelled_slot WHERE position BETWEEN ? AND ?
        ORDER BY position
    """, (first, last, first, last))


def _previous(db, parent):
    from platform_runtime.httpd import Conflict
    head = db.execute("""
        SELECT label, last_number, checksum FROM folio_impression
         ORDER BY last_number DESC LIMIT 1
    """).fetchone()
    if (head["label"] if head else None) != parent:
        raise Conflict("another book already occupies this shelf position")
    return (head["last_number"] + 1, head["checksum"]) if head else (1, "")


def _copy_book(db, label, first, last, previous_checksum):
    from platform_runtime.httpd import Conflict
    count = {"posting": 0, "stub": 0}
    principal = commission = 0
    number = first
    checksum = _imprint(_original(["cash folio", label, previous_checksum, first, last]))
    for row in _leaves(db, first, last):
        if row["position"] != number:
            raise Conflict("numbered leaf missing or used twice")
        number += 1
        leaf = dict(row)
        form = leaf["form"]
        if form == "stub":
            leaf = {key: leaf[key] for key in ("position", "form", "reference")}
        else:
            principal += row["principal"]
            commission += row["commission"]
        count[form] += 1
        original = _original(leaf)
        checksum = _imprint(checksum + "\n" + original)
        db.execute("INSERT INTO folio_leaf(book,number,content) VALUES(?,?,?)",
                   (label, row["position"], original))
    if number != last + 1:
        raise Conflict("the print run extends past the issued register")
    return {"postings": count["posting"], "stubs": count["stub"],
            "principal": principal, "commission": commission, "net": principal - commission,
            "checksum": checksum}


def bind_book(store, r):
    import json
    from platform_runtime.httpd import Conflict
    label = _book_id(r)
    last = r.get("through")
    parent = r.get("previous")
    if type(last) is not int or not 1 <= last < 2**63:
        raise ValueError("invalid final leaf number")
    if parent is not None and (not isinstance(parent, str) or not parent):
        raise ValueError("invalid previous book")
    with store.write() as db:
        sealed = db.execute("SELECT certificate FROM folio_impression WHERE label=?", (label,)).fetchone()
        if sealed:
            certificate = json.loads(sealed[0])
            if certificate["previous"] != parent or certificate["through"] != last:
                raise Conflict("bound book already has a different span")
            return certificate
        first, previous_checksum = _previous(db, parent)
        if last < first:
            raise ValueError("empty book")
        certificate = {"book": label, "previous": parent, "first": first, "through": last,
                       "prior_checksum": previous_checksum}
        certificate.update(_copy_book(db, label, first, last, previous_checksum))
        db.execute("INSERT INTO folio_impression VALUES(?,?,?,?,?,?)",
                   (label, parent, first, last, certificate["checksum"], _original(certificate)))
        return certificate


def open_book(store, r):
    import json
    label = _book_id(r)
    db = store.connect()
    bound = db.execute("SELECT certificate FROM folio_impression WHERE label=?", (label,)).fetchone()
    if bound is None:
        raise ValueError("unregistered book")
    certificate = json.loads(bound[0])
    cursor = r.get("after", certificate["first"] - 1)
    limit = r.get("count", 40)
    if type(limit) is not int or not 1 <= limit <= 256:
        raise ValueError("page must contain between 1 and 256 leaves")
    if type(cursor) is not int or not certificate["first"] - 1 <= cursor <= certificate["through"]:
        raise ValueError("page marker outside the bound book")
    rows = db.execute("SELECT content FROM folio_leaf WHERE book=? AND number>? ORDER BY number LIMIT ?",
                      (label, cursor, limit)).fetchall()
    leaves = [json.loads(row[0]) for row in rows]
    last = leaves[-1]["position"] if leaves else cursor
    if last != min(cursor + limit, certificate["through"]) or len(leaves) != last - cursor:
        raise RuntimeError("unable to recover all filed leaves")
    return {"certificate": certificate, "leaves": leaves,
            "after": last if last < certificate["through"] else None}
