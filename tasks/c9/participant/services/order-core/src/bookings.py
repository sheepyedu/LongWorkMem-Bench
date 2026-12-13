import json
from platform_runtime.peer import post
from platform_runtime.httpd import Conflict
from routebook import basis
from identity.pinning import bind_order



def step(store,request):
    event=request["payload"]
    now=request["now"]
    sk, booking,trace=event["segment_code"],event["booking_uuid"],event["trace_ref"]
    op=event["transition"]
    if op not in ("confirm","cancel","reverse"):
        raise ValueError("unknown booking transition")
    if "registered_party" in event:
        bound=bind_order(store,{"party":event["registered_party"],"booking":booking,"at":event["committed_at"]})
        if "registered_alias" in event and event["registered_alias"]!=bound["alias"]:
            raise Conflict("customer presented an alias outside its signed booking")
    material=json.dumps(event,sort_keys=True,separators=(",",":"))
    db=store.connect()
    prior=db.execute("SELECT request,outcome FROM intake WHERE trace_ref=?",(trace,)).fetchone()
    if prior is not None:
        if prior["request"]!=material:
            raise Conflict("conflicting admission for completed request")
        return json.loads(prior["outcome"])
    voucher=None
    if op=="cancel":
        post("LEDGER","/v1/void",{"reference":trace})
    if op!="cancel":
        q=basis(event,now)
        voucher={"journal_ref":trace,"booking_ref":booking,"cohort":sk,"region":event["jurisdiction"],
                 "effective_at":event["committed_at"],"posted_at":now,"source_position":event["source_position"],
                 "kind":op,"quote":q}
    if voucher is not None and "claim_id" in event:
        voucher["claim_id"]=event["claim_id"]
    result={"trace_ref":trace,"phase":{"cancel":"void","confirm":"booked","reverse":"adjusted"}[op]}
    with store.write() as db:
        prior=db.execute("SELECT request,outcome FROM intake WHERE trace_ref=?",(trace,)).fetchone()
        if prior is not None:
            if prior["request"]!=material:raise Conflict("conflicting concurrent admission")
            return json.loads(prior["outcome"])
        db.execute("INSERT INTO intake VALUES(?,?,?,?,?,?)",(trace,booking,sk,material,now,json.dumps(result)))
        db.execute("INSERT INTO bookings VALUES(?,?,?,?,?) ON CONFLICT(segment_code,booking_uuid) DO UPDATE SET "
                   "phase=excluded.phase,last_position=excluded.last_position",
                   (sk,booking,result["phase"],event["committed_at"],event["source_position"]))
        if voucher is not None:
            db.execute("INSERT INTO posting(trace_ref,payload) VALUES(?,?)",(trace,json.dumps(voucher)))
    return result


def pump(store,r):
    leased=post("DISPATCH","/v1/take",{"partition":"booking.lifecycle","now":r["now"],"ttl":60,"limit":r.get("limit",100)})
    done=[]
    for message in leased:
        step(store,{"now":r["now"],"payload":message["payload"]})
        done.append({"id":message["delivery_id"],"lease":message["lease"]})
    if done: post("DISPATCH","/v1/confirm",done)
    rows=store.connect().execute("SELECT trace_ref,payload FROM posting WHERE acknowledged=0 ORDER BY rowid LIMIT ?",
                                 (r.get("limit",100),)).fetchall()
    for row in rows:
        post("LEDGER","/v1/post",json.loads(row["payload"]))
        with store.write() as db:
            db.execute("UPDATE posting SET acknowledged=1 WHERE trace_ref=?",(row["trace_ref"],))
    return {"consumed":len(done),"posted":len(rows)}
