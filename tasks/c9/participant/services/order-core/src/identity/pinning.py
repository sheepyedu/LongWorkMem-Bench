from platform_runtime.httpd import Conflict
from .grants import resolve
from .registrations import registration


def bind_order(store,r):
    key=r["booking"];party=r["party"];at=r["at"]
    if not isinstance(key,str) or not key or type(at) is not int:raise ValueError("invalid identity binding")
    with store.write() as db:
        row=db.execute("SELECT * FROM order_binding WHERE party=? AND booking=?",(party,key)).fetchone()
        if row is not None:
            if row["committed"]!=at:raise Conflict("binding instant cannot be revised")
            return {"alias":row["alias"],"source":row["source"],"committed":row["committed"]}
        reg=registration(db,party)
        if at<reg["registered"]:raise ValueError("booking predates party registration")
        chosen=resolve(db,party,at)
        db.execute("INSERT INTO order_binding VALUES(?,?,?,?,?)",(party,key,at,chosen["alias"],chosen["source"]))
    return {**chosen,"committed":at}


def lookup(store,r):
    db=store.connect()
    if r.get("booking") is not None:
        row=db.execute("SELECT alias,source,committed FROM order_binding WHERE party=? AND booking=?",
                       (r["party"],r["booking"])).fetchone()
        if row:return {"binding":dict(row)}
    return {"binding":resolve(db,r["party"],r["as_of"])}
