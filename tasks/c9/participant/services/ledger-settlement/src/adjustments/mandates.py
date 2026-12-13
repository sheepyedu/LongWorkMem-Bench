"""Register immutable original terms against which partial correction authorities can be drawn."""
from platform_runtime.httpd import Conflict
from .schedule import Original


def accepted(db,customer,booking):
    r=db.execute("SELECT principal,commission,withheld,applied FROM original_mandate "
                 "WHERE customer=? AND booking=?",(customer,booking)).fetchone()
    if r is None:raise ValueError("unregistered original settlement")
    return Original(r["principal"],r["commission"],r["withheld"]),r["applied"]


def register(store,r):
    o=Original(r["principal"],r["commission"],r.get("withheld",0))
    customer,booking=r["customer"],r["booking"]
    if not isinstance(customer,str) or not customer or not isinstance(booking,str) or not booking:
        raise ValueError("invalid settlement owner or booking reference")
    with store.write() as db:
        db.execute("INSERT OR IGNORE INTO original_mandate VALUES(?,?,?,?,?,0)",
                   (customer,booking,o.principal,o.commission,o.withheld))
        prev,applied=accepted(db,customer,booking)
        if prev!=o:raise Conflict("different original settlement already registered")
    return {"original":o.principal,"applied":applied,"net":o.net}


def exposure(db,customer,booking):
    terms,applied=accepted(db,customer,booking)
    reserved=db.execute("SELECT coalesce(sum(amount),0) FROM settlement_claim WHERE customer=? AND booking=? "
                        "AND status IN ('pending','authorized')",(customer,booking)).fetchone()[0]
    return {"principal":terms.principal,"posted_corrections":applied,"reserved_corrections":reserved,
            "available":terms.principal-applied-reserved}
