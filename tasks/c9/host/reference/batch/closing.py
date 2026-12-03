from platform_runtime.publication import movement
from platform_runtime.peer import post
from platform_runtime.rolling import post_group
from publish import voucher


def closing_file(store,r):
    rows=store.connect().execute("SELECT j.*,o.report_delivered,o.partner_delivered FROM outbox o JOIN journal j ON o.position=j.position "
        "WHERE o.report_delivered=0 OR o.partner_delivered=0 ORDER BY j.cohort,j.source_position,j.position LIMIT ?",
        (min(1024,max(1,r.get("limit",100))),)).fetchall()
    reports=[movement(e) for e in rows if not e["report_delivered"]]
    partners=[dict(e) for e in rows if not e["partner_delivered"]]
    if reports:
        post_group("REPORT","/v1/receive-file","/v1/receive",reports)
        with store.write() as db:
            db.executemany("UPDATE outbox SET report_delivered=1 WHERE position=?",[(r["position"],) for r in reports])
    if partners:
        receipts=post("PARTNER","/v1/close-file",[voucher(e) for e in partners])["receipts"]
        updates=[(receipt,e["position"]) for e,receipt in zip(partners,receipts,strict=True)]
        with store.write() as db:db.executemany("UPDATE outbox SET partner_delivered=1,partner_receipt=? WHERE position=?",updates)
    return {"processed":len(rows)}
