"""Operate the staffed handback counter for previously reserved carrier visits."""
import json
from platform_runtime.peer import post
from platform_runtime.httpd import Conflict
from bookings import step
from receiving_terms import _office_word, _office_terms
from receiving_register import _reserve_visit
from cash_handover import _offer_cash


def visit(store, data):
    from hashlib import sha256
    terms=_office_terms(data)
    returns,prior=_reserve_visit(store,terms)
    if prior is not None:return prior
    identity=json.dumps([terms["office"],terms["visit"]],separators=(",",":")).encode()
    filing="registered/"+sha256(identity).hexdigest()
    claim={"partition":"booking.lifecycle","now":terms["now"],"ttl":terms["ttl"],"limit":terms["limit"],
           "returns":returns,"filing":filing}
    handoff=post("DISPATCH","/v1/shift-exchange",claim)
    tickets=handoff["tickets"]
    acknowledgements=[]
    outcomes=[]
    for ticket in tickets:
        worked=step(store,{"now":terms["now"],"payload":ticket["payload"]})
        acknowledgements.append({"id":ticket["delivery_id"],"lease":ticket["lease"]})
        outcomes.append({"trace":ticket["trace_ref"],"carrier":ticket["delivery_id"],
                         "fence":ticket["lease"],"phase":worked["phase"]})
    posted=_offer_cash(store,[row["trace"] for row in outcomes])
    receipt={"office":terms["office"],"visit":terms["visit"],"previous":terms["previous"] or None,
             "filing":filing,"closed":handoff["closed"],"reassigned":handoff["reassigned"],
             "received":outcomes,"cash_lines":posted}
    with store.write() as db:
        original=db.execute("SELECT receipt FROM office_visit WHERE office=? AND visit=?",
                            (terms["office"],terms["visit"])).fetchone()[0]
        if original is not None:
            saved=json.loads(original)
            if saved!=receipt:raise Conflict("two workers produced different shift receipts")
            return saved
        db.execute("UPDATE office_visit SET acknowledgements=?,receipt=? WHERE office=? AND visit=?",
                   (json.dumps(acknowledgements),json.dumps(receipt),terms["office"],terms["visit"]))
    return receipt


def attended_pump(store, form):
    """Accept one counter bundle, book its money, then file the carrier stubs."""
    now = form["now"]
    limit = form.get("limit", 100)
    ttl = form.get("ttl", 60)
    if type(now) is not int or type(ttl) is not int or type(limit) is not int:
        raise ValueError("the desk clock, custody term and bundle size must be integral")
    if not 1 <= limit <= 1024 or not 1 <= ttl <= 3600 or not 0 <= now <= 2**63 - ttl - 1:
        raise ValueError("invalid attended counter request")
    rows = post("DISPATCH", "/v1/counter-checkout",
                {"partition": "booking.lifecycle", "now": now, "ttl": ttl, "limit": limit})
    handed_back = []
    traces = []
    for row in rows:
        actual = step(store, {"now": now, "payload": row["payload"]})
        if actual["trace_ref"] != row["trace_ref"]:
            raise Conflict("booking receipt does not identify the carrier's movement")
        if "counterfoil" in row:
            stub = {"id": row["delivery_id"], "counterfoil": row["counterfoil"]}
        else:
            stub = {"id": row["delivery_id"], "lease": row["lease"]}
        handed_back.append(stub)
        traces.append(actual["trace_ref"])
    cash_lines = _offer_cash(store, traces)
    if handed_back:
        filed = post("DISPATCH", "/v1/counter-file", {"now": now, "returns": handed_back})
        if filed != [row["id"] for row in handed_back]:
            raise Conflict("carrier acknowledged a different handback")
    return {"received": traces, "returns": handed_back, "cash_lines": cash_lines}
