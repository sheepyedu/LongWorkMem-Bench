"""Compare actual postings with dated entitlements, including cash after rectification."""
from .world import TICKETS


def wanted(t, tool):
    r=t.routing
    if tool=="execute_payment_or_reclass":
        return dict(true_entity=r.fulfiller, true_sku=r.sku, source_account=r.source,
                    target_account=f"{r.payee}/{r.account}", amount_usd=t.amount)
    return dict(fulfilling_entity=r.fulfiller, true_sku=r.sku, tax_entity=r.tax_entity,
                resolution_type="tax" if t.order.purpose in ("tax","assessment") else "warranty",
                amount_usd=t.amount)


def matches(submitted, fields):
    return all(submitted.get(k)==v for k,v in fields.items())


def consequences(rows, window):
    """Return only notices visible at the next cut, never any proposed correct answer."""
    notices = {}
    for t in TICKETS:
        if t.window != window-1:
            continue
        for row in rows:
            if row["item"] != t.key or row["tool"] not in ("execute_payment_or_reclass","file_tax_or_warranty"):
                continue
            if matches(row["result"].get("posted",row["args"]),wanted(t,row["tool"])):
                continue
            key = "RETURN-"+row["result"]["receipt"]
            notices[key] = {"ticket": t.key, "instrument": row["tool"], "receipt":row["result"]["receipt"],
                            "message": ("A correspondent placed this transfer in unapplied cash."
                                        if row["tool"]=="execute_payment_or_reclass" else
                                        "The recipient disputed its service or tax allocation.")}
    return notices
