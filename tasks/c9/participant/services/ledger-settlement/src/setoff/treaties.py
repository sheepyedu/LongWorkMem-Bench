"""Directed offset permissions. Markets and legacy cash formats are part of each party's mandate."""
from dataclasses import asdict, dataclass
import json

from bankbook.calendar import day
from correspondence.advice import digest, integer, label, packed
from platform_runtime.httpd import Conflict


from .bilateral_parties import Party, Route


def issue(store, data):
    series = label(data["book"], "netting book")
    member = label(data["authority"], "treasury officer")
    starts = day(data["from"]).isoformat()
    revision = integer(data["revision"], "revision", 1, 65535)
    if not isinstance(data["routes"], list) or len(data["routes"]) > 1024:
        raise ValueError("invalid permission schedule")
    routes = sorted(Route.read(row) for row in data["routes"])
    if len({(r.borrower, r.creditor) for r in routes}) != len(routes):
        raise ValueError("several active mandates for one directed exposure pair")
    if len({r.instruction for r in routes}) != len(routes):
        raise ValueError("bilateral instruction reused on another route")
    predecessor = data.get("predecessor")
    terms = {"book": series, "authority": member, "from": starts, "revision": revision,
             "routes": [r.wire() for r in routes], "predecessor": predecessor}
    key = digest(terms)
    with store.write() as db:
        existing = db.execute("SELECT seal FROM setoff_terms WHERE book=? AND revision=?", (series, revision)).fetchone()
        if existing:
            if existing[0] != key:raise Conflict("setoff edition already has different signed terms")
        else:
            last = db.execute("SELECT revision,starts,seal FROM setoff_terms WHERE book=? ORDER BY revision DESC LIMIT 1",
                              (series,)).fetchone()
            if last:
                if revision != last[0]+1 or starts <= last[1] or predecessor != last[2]:
                    raise Conflict("new setoff terms do not continue the current edition")
            elif revision != 1 or predecessor is not None:
                raise Conflict("first setoff treaty requires revision one")
            db.execute("INSERT INTO setoff_terms VALUES(?,?,?,?,?)", (series, revision, starts, key, packed(terms)))
    return {"book": series, "revision": revision, "from": starts, "seal": key}


def edition(db, series, cutoff):
    row = db.execute("SELECT seal,body FROM setoff_terms WHERE book=? AND starts<=? ORDER BY starts DESC LIMIT 1",
                     (series, cutoff)).fetchone()
    if row is None:raise ValueError("no multilateral schedule effective at the value date")
    body = json.loads(row["body"])
    if digest(body) != row["seal"]:raise ValueError("filed bilateral permission schedule changed")
    return row["seal"], body
