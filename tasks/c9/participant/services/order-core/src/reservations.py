from platform_runtime.httpd import Conflict
from platform_runtime.peer import PeerResponseError,post


def record_hold(db,r):
    row=db.execute("SELECT * FROM holds WHERE ticket=?",(r["ticket"],)).fetchone()
    if row and (row["booking_uuid"],row["pool"],row["units"])!=(r["merchant"],r["pool"],r["units"]):
        raise Conflict("ticket terms changed")
    db.execute("INSERT OR IGNORE INTO holds VALUES(?,?,?,?,'pending')",
               (r["ticket"],r["merchant"],r["pool"],r["units"]))


def read_authority(store,request):
    ticket=request["ticket"]
    saved=store.connect().execute("""
        SELECT a.advice,a.series,a.committed,h.pool,h.booking_uuid,h.units
        FROM hold_authority a JOIN holds h USING(ticket) WHERE a.ticket=?
    """,(ticket,)).fetchone()
    advice=request.get("advance_advice")
    standing=request.get("standing")
    if saved is not None:
        if (not isinstance(standing,dict) or
                (advice,standing.get("series"),standing.get("committed"),request["pool"],request["merchant"],request["units"])
                !=tuple(saved)):
            raise Conflict("reissued warrant changed the original cash backing")
    if advice is None:
        return None
    if not isinstance(standing,dict):
        raise Conflict("cash-backed drawings require a standing facility")
    try:
        post("LEDGER","/v1/advance-position",{"number":advice})
    except PeerResponseError as exc:
        if not exc.operation_unavailable():raise
        if saved is None:
            raise Conflict("this ledger edition can service existing cash-backed warrants only") from exc
        # The return can have crossed the original booking acknowledgement. Ask
        # the compatible owner for the current disposition of the same warrant.
        record=post("LEDGER","/v1/scheduled-warrant",{"ticket":ticket})
        if ((record.get("merchant"),record.get("pool"),record.get("units"),
             record.get("series"),record.get("committed"))!=
                (request["merchant"],request["pool"],request["units"],saved["series"],saved["committed"])
                or type(record.get("closed")) is not bool):
            raise Conflict("ledger does not recognize the retained warrant")
        return {"accepted":True,"closed":record["closed"]}
    return None


def reserve(store,r):
    retained=read_authority(store,r)
    if retained is not None:return retained
    with store.write() as db:
        record_hold(db,r)
        accepted=post("LEDGER","/v1/allocate",r)
        state=("closed" if accepted.get("closed") else "held") if accepted["accepted"] else "rejected"
        db.execute("UPDATE holds SET state=? WHERE ticket=?",(state,r["ticket"]))
        if accepted["accepted"] and r.get("advance_advice") is not None:
            db.execute("INSERT OR IGNORE INTO hold_authority VALUES(?,?,?,?)",
                       (r["ticket"],r["advance_advice"],r["standing"]["series"],r["standing"]["committed"]))
    return accepted


def notice(store,r):
    with store.write() as db:
        prior=db.execute("SELECT ticket FROM sweep_notice WHERE operation=?",(r["operation"],)).fetchone()
        if prior and prior["ticket"]!=r["ticket"]:raise Conflict("notice changed")
        db.execute("INSERT OR IGNORE INTO sweep_notice VALUES(?,?)",(r["operation"],r["ticket"]))
        db.execute("UPDATE holds SET state='closed' WHERE ticket=?",(r["ticket"],))
    return {"acknowledged":True}
