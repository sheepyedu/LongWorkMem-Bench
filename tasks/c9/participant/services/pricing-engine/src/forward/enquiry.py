"""Resolve one binding delivery without reissuing or consuming a merchant's forward."""
import json
from platform_runtime.httpd import Conflict
from publication.terms import integral, stamp, text
from .contract import seal
from .entitlement import Entitlement
from .register import read
from .nominations import nominate
from .register import offer, withdraw


def resolve(store, data):
    key = text(data["ticket"], "nomination ticket")
    db = store.connect()
    row = db.execute("SELECT receipt FROM forward_ticket WHERE ticket=?", (key,)).fetchone()
    if row is None:
        raise ValueError("unknown binding nomination")
    ticket = json.loads(row["receipt"])
    form = ticket["instruction"]
    actual = (
        text(data["receipt"], "nomination receipt"), text(data["merchant"], "customer"), text(data["market"], "market"),
        text(data["currency"], "currency"), text(data["booking"], "booking"), stamp(data["committed_at"]),
        integral(data["sequence"], "sequence", 1, 2**63-1), integral(data["units"], "units", 1, 10**12)
    )
    expected = (ticket["receipt"],ticket["merchant"],ticket["market"],ticket["currency"],form["booking"],
                form["committed_at"],form["sequence"],form["units"])
    if actual != expected or data["action"] != "confirm":
        raise Conflict("nomination does not match the submitted booking")
    return {**ticket["basis"], "forward_receipt": ticket["receipt"]}


def blotter(store, data):
    key = text(data["offer_seal"], "sealed offer")
    after = integral(data.get("after", 0), "blotter cursor", 0, 2**63-1)
    limit = integral(data.get("limit", 64), "page size", 1, 256)
    db = store.connect()
    db.execute("BEGIN")
    try:
        row = read(db, key)
        document = json.loads(row["document"])
        if seal(document) != key:
            raise ValueError("recorded offer differs from the issued document")
        entitlement = Entitlement.from_offer(document)
        used, count = db.execute("SELECT coalesce(sum(units),0),count(*) FROM forward_ticket WHERE offer_seal=?", (key,)).fetchone()
        projected = entitlement.position(used)
        rows = db.execute(
            "SELECT rowid,receipt FROM forward_ticket WHERE offer_seal=? AND rowid>? ORDER BY rowid LIMIT ?",
            (key, after, limit+1)
        ).fetchall()
        return {
            "offer": key, "authority": document["terms"]["authority"], "closed_at": row["closed_at"],
            "nominations": count, "committed": projected.amounts(), "used_units": used,
            "available_units": entitlement.face-used, "rows": [json.loads(r["receipt"]) for r in rows[:limit]],
            "next": rows[limit-1]["rowid"] if len(rows)>limit else None
        }
    finally:
        db.rollback()


ROUTES = {"/v1/forward-offer": offer, "/v1/withdraw-offer": withdraw, "/v1/forward-nominate": nominate,
          "/v1/forward-consideration": resolve, "/v1/forward-blotter": blotter}
