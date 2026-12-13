from platform_runtime.publication import movement
from platform_runtime.peer import post
from publish import voucher


def release_file(store,r):
    rows=store.connect().execute("SELECT j.*,o.report_delivered,o.partner_delivered FROM outbox o "
        "JOIN journal j ON j.position=o.position WHERE o.report_delivered=0 OR o.partner_delivered=0 ORDER BY position LIMIT ?",
        (min(512,max(1,r.get("limit",100))),)).fetchall()
    with store.write() as db:
        for e in rows:
            if not e["report_delivered"]:
                post("REPORT","/v1/receive",movement(e))
                db.execute("UPDATE outbox SET report_delivered=1 WHERE position=?",(e["position"],))
    pending=[e for e in rows if not e["partner_delivered"]]
    if pending:
        acknowledgements=post("PARTNER","/v1/close-file",[voucher(e) for e in pending])["receipts"]
        with store.write() as db:
            db.executemany("UPDATE outbox SET partner_delivered=1,partner_receipt=? WHERE position=?",
                           [(key,e["position"]) for key,e in zip(acknowledgements,pending,strict=True)])
    return {"processed":len(rows)}
