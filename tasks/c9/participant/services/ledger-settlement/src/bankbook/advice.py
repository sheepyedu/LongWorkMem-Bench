"""Issue historical advice against a closed bank statement and its voucher population."""
import json
from correspondence.advice import label
from platform_runtime.httpd import Conflict


def advice(store, request):
    ref=label(request["reference"],"remittance reference")
    number=label(request["statement"],"bank statement")
    db=store.connect()
    stmt=db.execute("""
        SELECT s.period_end,s.currency,s.route,c.proof FROM bank_statement s
        JOIN bank_close c ON c.statement=s.number WHERE s.number=?""",(number,)).fetchone()
    if not stmt:raise ValueError("a closed bank statement is required")
    release=db.execute("""
        SELECT p.body,r.cutoff FROM bank_payment p JOIN bank_release r ON r.document=p.document
        WHERE p.reference=?""",(ref,)).fetchone()
    if not release:raise ValueError("unknown remittance reference")
    payment=json.loads(release["body"])
    if (payment["route"],payment["currency"])!=(stmt["route"],stmt["currency"]) or release["cutoff"]>stmt["period_end"]:
        raise Conflict("instruction is outside the statement scope")
    vouchers=[dict(row) for row in db.execute("""
        SELECT voucher,amount FROM bank_member WHERE reference=? ORDER BY voucher""",(ref,))]
    lines=[dict(row) for row in db.execute("""
        SELECT a.amount,l.entry,l.statement,l.kind,l.body FROM bank_allocation a
        JOIN bank_decision d ON d.id=a.decision JOIN bank_line l ON l.route=d.route AND l.entry=d.entry
        JOIN bank_statement s ON s.number=l.statement WHERE a.reference=? AND s.period_end<=?
        ORDER BY s.period_end,l.ordinal""",(ref,stmt["period_end"]))]
    for item in lines:
        posted = json.loads(item.pop("body"))
        item["booked"] = posted["booked"]
        item["value_date"] = posted["value_date"]
    paid=sum(item["amount"] for item in lines)
    effective=sum(item["amount"] for item in lines if item["value_date"] <= stmt["period_end"])
    return {"statement":number,"proof":stmt["proof"],"instruction":payment,"vouchers":vouchers,
            "entries":lines,"paid":paid,"value_paid":effective,"awaiting_value":paid-effective,"outstanding":payment["amount"]-paid}
