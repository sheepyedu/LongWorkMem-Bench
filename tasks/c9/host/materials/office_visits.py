"""Compare actual customer slips with recorded shifts at the booking desk and carrier."""
from ..protocol import BusinessRefusal


def _carrier_form(visit,result,prior):
    return {"filing":result["filing"],"partition":"booking.lifecycle","now":visit["now"],"ttl":60,
            "limit":visit["limit"],"returns":[{"id":r["carrier"],"lease":r["fence"]} for r in prior]}


def process(line, period, keys, at):
    if len(keys)!=72:raise ValueError("unexpected trading day population")
    previous=None
    offered=[]
    history=[]
    for label,count,first in (("morning",36,0),("relief",36,36),("close",0,72)):
        form={"office":"Continental receipts","visit":period+"/"+label,"now":at,"limit":count}
        if previous:form["previous"]=previous
        # Use a different legal desk per monthly docket and preserve its internal
        # predecessor chain through the handback and final return.
        form["office"]+="/"+period
        receipt=line.request("orders","office-visit",form)
        if receipt!=line.request("orders","office-visit",form):
            raise ValueError("lost local reply changed the recorded commercial visit")
        presented=[r["trace"] for r in receipt["received"]]
        if (presented!=keys[first:first+count] or receipt["cash_lines"]!=count or receipt["reassigned"] or
                receipt["closed"]!=[r["carrier"] for r in offered]):
            raise ValueError("filed shift does not reconcile to actual custody and booking receipts")
        carrier=_carrier_form(form,receipt,offered)
        external=line.request("dispatcher","shift-exchange",carrier)
        if [(t["trace_ref"],t["delivery_id"],t["lease"]) for t in external["tickets"]]!=[
                (t["trace"],t["carrier"],t["fence"]) for t in receipt["received"]]:
            raise ValueError("carrier and receiving desk signed different custody")
        history.append((form,receipt,carrier,external))
        offered=receipt["received"];previous=form["visit"]
    return history


def verify_restart(line,history):
    for form,original,carrier,external in history:
        if line.request("orders","office-visit",form)!=original:
            raise ValueError("stored receiving-office record changed after rotation")
        if line.request("dispatcher","shift-exchange",carrier)!=external:
            raise ValueError("archived shift did not reproduce its original lease terms")
        try:
            line.request("dispatcher","shift-exchange",{**carrier,"now":carrier["now"]+1})
        except BusinessRefusal:
            pass
        else:
            raise ValueError("carrier accepted amended terms under an old filing number")
    return [[r["visit"],len(r["closed"]),len(r["reassigned"]),len(r["received"]),r["cash_lines"]]
            for _,r,_,_ in history]


def interrupted_counter(cluster, image, line, refs, at):
    """An operating clerk loses six unfiled stubs after three local bookings."""
    lane = "booking.lifecycle"
    request = {"partition": lane, "limit": 6, "now": at-1, "ttl": 90}
    batch = line.request("dispatcher", "counter-checkout", request)
    if [row["trace_ref"] for row in batch] != refs[:6]:
        raise ValueError("the attended desk received another customer's envelopes")
    if any("lease" in row or not row.get("counterfoil") for row in batch):
        raise ValueError("the attending clerk was issued different custody terms")
    before = line.request("dispatcher", "backlog", {"partition": lane, "now": at})
    if before["inflight"] != len(batch):
        raise ValueError("issued counter envelopes were not held for the clerk")
    second = line.request("dispatcher","counter-checkout",{**request,"now":at,"limit":len(refs)})
    if (len(second)!=before["offerable"] or len(second)!=0
            or before["waiting_for_predecessor"]!=len(refs)-len(batch)
            or before["next_checkout"]!=request["now"]+request["ttl"]):
        raise ValueError("another clerk's actual checkout differs from the queue census")
    original = []
    for row in batch[:3]:
        outcome = line.request("orders", "event", {"now": at, "payload": row["payload"]})
        if outcome["trace_ref"] != row["trace_ref"]:
            raise ValueError("local booking has a different commercial reference")
        original.append(outcome)
    cut = line.request("dispatcher", "desk-cut", {})
    cluster.replace("dispatcher", image, abrupt=True)
    after = line.request("dispatcher", "backlog", {"partition": lane, "now": at})
    if after["inflight"] or after["visible"] != before["visible"] + 6:
        raise ValueError("unfiled custody did not return when the counter reopened")
    if after["offerable"]!=len(refs) or after["waiting_for_predecessor"]:
        raise ValueError("reopened counter retained a fictitious predecessor fence")
    if line.request("dispatcher", "desk-cut", {}) != cut:
        raise ValueError("an interrupted counter wrote a fictitious handback")
    stale = [{"id": row["delivery_id"], "counterfoil": row["counterfoil"]} for row in batch]
    try:
        line.request("dispatcher", "counter-file", {"now": at, "returns": stale})
    except BusinessRefusal:
        pass
    else:
        raise ValueError("a predecessor clerk could settle the interrupted batch")
    return {"received": [row["trace_ref"] for row in batch], "original": original,
            "visible_before": before["visible"], "visible_after": after["visible"],
            "offerable_before":before["offerable"], "offerable_after":after["offerable"],
            "blocked":before["waiting_for_predecessor"], "second_clerk_received":len(second)}


def discharged_counter(original, remits, journals):
    by_ref = {row["journal_ref"]: row for row in journals}
    local = {row["trace_ref"]: row["phase"] for row in original["original"]}
    report = []
    for ref in original["received"]:
        signed = remits[ref]
        journal = by_ref[ref]
        if journal["cohort"] != signed["customer"] or journal["source_position"] != signed["sequence"]:
            raise ValueError("recovered booking and recipient disagree on the movement")
        report.append((signed["customer"], signed["sequence"], ref, local.get(ref, "awaiting booking"),
                       journal["position"], signed["principal"], signed["commission"], signed["proceeds"]))
    return report
