from platform_runtime.httpd import Conflict
from platform_runtime.peer import post
from standing.warrants import bind as bind_schedule


def positive(r):
    qty=r["units"]
    if type(qty) is not int or qty<1:
        raise ValueError("units must be a positive integer")
    return qty


def fund(store,r):
    qty=positive(r)
    with store.write() as db:
        row=db.execute("SELECT funded FROM pool_opening WHERE pool=?",(r["pool"],)).fetchone()
        if row is not None and row[0]!=qty:raise Conflict("funding key previously recorded with a different quantity")
        db.execute("INSERT OR IGNORE INTO pool_opening VALUES(?,?)",(r["pool"],qty))
        db.execute("INSERT OR IGNORE INTO appropriation VALUES(?,?,0)",(r["pool"],qty))
    return {"funded":qty}


def allocate(store,r):
    qty=positive(r)
    balance=store.connect().execute("SELECT available FROM appropriation WHERE pool=?",(r["pool"],)).fetchone()
    quoted=balance["available"] if balance else None
    with store.write() as db:
        row=db.execute("SELECT * FROM allocations WHERE ticket=?",(r["ticket"],)).fetchone()
        if row is not None:
            if (row["pool"],row["units"],row["merchant"])!=(r["pool"],qty,r["merchant"]):
                raise Conflict("ticket already allocated on other terms")
            bind_schedule(db,r,replay=True)
            return {"accepted":True,"closed":bool(row["closed"])}
        if quoted is None or quoted<qty:return {"accepted":False,"reason":"insufficient"}
        db.execute("UPDATE appropriation SET available=?,reserved=reserved+? WHERE pool=?",(quoted-qty,qty,r["pool"]))
        db.execute("INSERT INTO allocations(ticket,pool,units,merchant) VALUES(?,?,?,?)",
                   (r["ticket"],r["pool"],qty,r["merchant"]))
        bind_schedule(db,r)
    return {"accepted":True,"closed":False}


def book_sweep(db,r):
    previous=db.execute("SELECT * FROM sweep_result WHERE operation=?",(r["operation"],)).fetchone()
    if previous:
        if previous["original_ticket"]!=r["ticket"]:raise Conflict("sweep identity reused")
        return dict(previous)
    allocation=db.execute("SELECT * FROM allocations WHERE ticket=?",(r["ticket"],)).fetchone()
    if allocation is None:raise ValueError("no original reservation")
    qty=0 if allocation["closed"] else allocation["units"]
    if qty:
        db.execute("UPDATE allocations SET closed=1 WHERE ticket=?",(r["ticket"],))
        db.execute("UPDATE appropriation SET available=available+?,reserved=reserved-? WHERE pool=?",
                   (qty,qty,allocation["pool"]))
    db.execute("INSERT INTO sweep_result VALUES(?,?,?,?,0)",
               (r["operation"],r["ticket"],qty,allocation["merchant"]))
    return {"operation":r["operation"],"original_ticket":r["ticket"],"released":qty,"notified":0}


def notify(r):
    post("BOOKING_CALLBACK","/v1/notice",{"operation":r["operation"],"ticket":r["original_ticket"]})


def sweep(store,r):
    with store.write() as db:
        receipt=book_sweep(db,r)
        if not receipt["notified"]:
            notify(receipt)
            db.execute("UPDATE sweep_result SET notified=1 WHERE operation=?",(r["operation"],))
    return {"released":receipt["released"]}


def summary(store,r):
    cur=store.connect().execute("SELECT o.funded,p.available,p.reserved,(SELECT coalesce(sum(a.units),0) "
        "FROM allocations a WHERE a.pool=p.pool AND a.closed=0) AS outstanding FROM appropriation p "
        "JOIN pool_opening o ON o.pool=p.pool WHERE p.pool=?",(r["pool"],)).fetchone()
    if not cur:raise ValueError("unknown appropriation")
    return dict(cur)
