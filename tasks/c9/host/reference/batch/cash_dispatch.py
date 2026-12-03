"""Send each receiver its immutable projection, then group durable acknowledgements."""
from platform_runtime.peer import post
from platform_runtime.rolling import post_group
from platform_runtime.publication import movement
from publish import voucher


def closing_file(store, request):
    limit=min(1024,max(1,request.get("limit",100)))
    db=store.connect()
    remaining=db.execute(
        "SELECT j.*,o.report_delivered,o.partner_delivered FROM outbox o INDEXED BY unfinished_movements "
        "CROSS JOIN journal j ON j.position=o.position WHERE o.report_delivered=0 OR o.partner_delivered=0 "
        "ORDER BY j.cohort,j.source_position,j.position LIMIT ?",(limit,)).fetchall()
    if not remaining:
        return {"processed":0}
    cash=[row for row in remaining if not row["partner_delivered"]]
    statements=[row for row in remaining if not row["report_delivered"]]
    signed=[]
    posted=[]
    failure=None
    if cash:
        try:
            receipts=post("PARTNER","/v1/close-file",[voucher(row) for row in cash])["receipts"]
            signed=[(receipt,row["position"]) for receipt,row in zip(receipts,cash,strict=True)]
        except OSError as exc:
            failure=exc
    if statements:
        try:
            post_group("REPORT","/v1/receive-file","/v1/receive",[movement(row) for row in statements])
            posted=[(row["position"],) for row in statements]
        except OSError as exc:
            if failure is None:failure=exc
    if signed or posted:
        with store.write() as transaction:
            transaction.executemany("UPDATE outbox SET partner_delivered=1,partner_receipt=? WHERE position=?",signed)
            transaction.executemany("UPDATE outbox SET report_delivered=1 WHERE position=?",posted)
    if failure is not None:
        raise failure
    return {"processed":len(remaining)}
