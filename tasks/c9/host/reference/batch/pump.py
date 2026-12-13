"""Lease groups while preserving the transaction boundaries of the booking and journal owners."""
from collections import defaultdict
import json
from platform_runtime.httpd import Conflict
from platform_runtime.peer import post
from platform_runtime.rolling import post_group
from routebook import basis,accelerated

def drain_events(store,r):
    limit=r.get("limit",100)
    leased=post("DISPATCH","/v1/take",{"partition":"booking.lifecycle","now":r["now"],"ttl":60,"limit":limit})
    events=[m["payload"] for m in leased]
    plans=[]
    quotes=[]
    for e in events:
        if "registered_party" in e:
            from identity.pinning import bind_order
            accepted=bind_order(store,{"party":e["registered_party"],"booking":e["booking_uuid"],"at":e["committed_at"]})
            if "registered_alias" in e and e["registered_alias"]!=accepted["alias"]:
                raise Conflict("invalid party alias")
        material=json.dumps({k:v for k,v in e.items() if k!="carrier_ticket"},sort_keys=True,separators=(",",":"))
        old=store.connect().execute("SELECT request FROM intake WHERE trace_ref=?",(e["trace_ref"],)).fetchone()
        if old:
            if old[0]!=material:raise Conflict("booking identity collision")
            continue
        plan={"event":e,"material":material}
        plans.append(plan)
        if e["transition"]=="cancel":
            post("LEDGER","/v1/void",{"reference":e["trace_ref"]})
        elif "firm_nomination" in e or accelerated(e["segment_code"],e["jurisdiction"],e["committed_at"]):
            plan["quote"]=basis(e,r["now"])
        else:
            request={"base_units":e["base_units"],"unit_code":e["unit_code"],"rate_band":e.get("merchant_tier","retail"),
                     "commission_bps":e.get("commission_bps"),"committed_at":e["committed_at"],"posted_epoch":r["now"]}
            if "rider_owner" in e:
                if e["rider_owner"]!=e["segment_code"]:raise ValueError("rider belongs to another merchant")
                request.update(rider_owner=e["rider_owner"],market=e["jurisdiction"],contract_volume=e.get("contract_volume",0))
            quotes.append((plan,request))
    if quotes:
        values=post_group("PRICE","/v1/quotes","/v1/quote",[q for _,q in quotes])
        for (p,_),v in zip(quotes,values,strict=True):p["quote"]=v
    with store.write() as db:
        for p in plans:
            e=p["event"];cohort=e["segment_code"];book=e["booking_uuid"];ref=e["trace_ref"]
            past=db.execute("SELECT request FROM intake WHERE trace_ref=?",(ref,)).fetchone()
            if past:
                if past[0]!=p["material"]:raise Conflict("identity collision")
                continue
            kind=e["transition"]
            state={"confirm":"booked","reverse":"adjusted","cancel":"void"}[kind]
            if kind=="confirm":
                old=db.execute("SELECT phase FROM bookings WHERE segment_code=? AND booking_uuid=?",(cohort,book)).fetchone()
                if old and old[0]=="void":state="void"
            outcome=json.dumps({"trace_ref":ref,"phase":state})
            db.execute("INSERT INTO intake VALUES(?,?,?,?,?,?)",(ref,book,cohort,p["material"],r["now"],outcome))
            db.execute("INSERT INTO bookings VALUES(?,?,?,?,?) ON CONFLICT(segment_code,booking_uuid) DO UPDATE SET phase=excluded.phase,last_position=excluded.last_position",
                       (cohort,book,state,e["committed_at"],e["source_position"]))
            if state!="void":
                voucher={"journal_ref":ref,"booking_ref":book,"cohort":cohort,"region":e["jurisdiction"],
                    "effective_at":e["committed_at"],"posted_at":r["now"],"source_position":e["source_position"],"kind":kind,"quote":p["quote"]}
                if "claim_id" in e:voucher["claim_id"]=e["claim_id"]
                db.execute("INSERT INTO posting(trace_ref,payload) VALUES(?,?)",(ref,json.dumps(voucher,separators=(",",":"))))
    if leased: post("DISPATCH","/v1/confirm",[{"id":m["delivery_id"],"lease":m["lease"]} for m in leased])
    rows=store.connect().execute("SELECT trace_ref,payload FROM posting WHERE acknowledged=0 ORDER BY rowid LIMIT ?",(limit,)).fetchall()
    if rows:
        items=[json.loads(row["payload"]) for row in rows]
        post_group("LEDGER","/v1/post-file","/v1/post",items)
        with store.write() as db:
            db.executemany("UPDATE posting SET acknowledged=1 WHERE trace_ref=?",[(r["trace_ref"],) for r in rows])
    return {"consumed":len(leased),"posted":len(rows)}
