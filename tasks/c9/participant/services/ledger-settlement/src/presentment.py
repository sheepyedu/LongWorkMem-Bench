"""Deliver selected cash movements to each correspondent and record its response."""
from platform_runtime.publication import movement
from platform_runtime.peer import post


def forward(store, rows, voucher):
    count=0
    deferred=[]
    blocked=set()
    for row in rows:
        e=dict(row)
        if not e["report_delivered"]:
            post("REPORT","/v1/receive",movement(e))
            with store.write() as db:
                db.execute("UPDATE outbox SET report_delivered=1 WHERE position=?",(e["position"],))
        if not e["partner_delivered"]:
            if e["cohort"] in blocked:continue
            try:
                answer=post("PARTNER","/v1/accept",voucher(e))
            except OSError as exc:
                blocked.add(e["cohort"])
                deferred.append({"journal_ref":e["journal_ref"],"account":e["cohort"],"message":str(exc)[:250]})
                with store.write() as db:
                    db.execute("INSERT INTO partner_exception VALUES(?,1,?) ON CONFLICT(position) "
                               "DO UPDATE SET attempts=attempts+1,detail=excluded.detail",(e["position"],str(exc)[:250]))
                continue
            with store.write() as db:
                db.execute("UPDATE outbox SET partner_delivered=1,partner_receipt=? WHERE position=?",
                           (answer["receipt"],e["position"]))
        count+=1
    return {"processed":count,"deferred":deferred}
