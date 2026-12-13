"""Collect the preceding plant's weak signals separately from the later enterprise incident."""
from ..cluster import Cluster
from ..flow import admission, Line


def capture(image):
    origin = "EU-Tenant-1"
    before, after = 172797, 172814
    slips = [
        admission(origin, n, gross_minor=4321, ingress_ts=epoch, market="EU",
                  order_ref=f"night-desk/{n}", x_req_dedup_id=f"night-slip/{n}")
        for n, epoch in enumerate((before, after), 1)
    ]
    with Cluster({role:image for role in Cluster.names},trace_owners=True) as c:
        line = Line(c)
        admissions = []
        for slip in slips:
            ref = line.deliver(slip, slip["ingress_ts"])
            admissions.append({"received":slip["ingress_ts"], "slip":slip["x_req_dedup_id"], "carrier":ref})
        daybook = line.request("ledger","changes",{"after":0,"limit":16})["entries"]
        policies = [line.request("price","rate",{"band":"retail","currency":"EUR","at":at})
                    for at in (before,after)]
        external = c.partner_records()
        exports = c.observations("cache")
        if (len(daybook)!=2 or len(external)!=2 or not any(r.get("hit") for r in exports)
                or policies[0]["authority"]==policies[1]["authority"]
                or daybook[1]["authority"]!=policies[0]["authority"]):
            raise ValueError("the prior release did not exhibit the expected short tariff discrepancy")
        # On this preceding shift the two handoffs ran separately. They document
        # ownership in each direction without purporting to show a lock cycle.
        line.request("ledger","fund",{"pool":"night-float","units":2})
        line.request("orders","reserve",{"pool":"night-float","merchant":"Tide","units":1,"ticket":"night-hold/3"})
        line.request("ledger","sweep",{"ticket":"night-hold/3","operation":"night-close/7"})
        from .writer_graph import read,intervals
        held,_,calls,names=intervals(read(c,"orders")+read(c,"ledger"))
        directions=[]
        for parent,child,beg,end in calls:
            if child not in names or parent not in names:continue
            if names[parent]["operation"] not in ("/v1/sweep","/v1/reserve"):continue
            directions.append({"caller":names[parent],"callee":names[child],"start_ns":beg,"finish_ns":end,
                               "inside_write":any(span==parent and a<=beg and end<=b for _,span,a,b in held)})
        if {d["caller"]["service"] for d in directions if d["inside_write"]}!={"ledger","orders"}:
            raise ValueError("missing original two-owner handoff evidence")
        retry_at = after+36*3600
        again = line.admit(slips[0],retry_at)
        delivery = line.request("dispatcher","take",{"partition":"booking.lifecycle","now":retry_at,"ttl":30,"limit":8})
        leases = [{"trace":v["trace_ref"],"carrier":v["delivery_id"],"fence":v["lease"]} for v in delivery]
        return [
            {"source":"night cash desk","topic":"effective-window","observed":[
                {"booking":r["booking_ref"],"at":r["effective_at"],"posted":r["authority"],
                 "cash_fee":r["fee_atoms"]} for r in daybook]},
            {"source":"night regional tap","topic":"cache-window","observed":exports},
            {"source":"rate publication desk","topic":"published-change","observed":[
                {"as_of":at,"edition":p["authority"],"from":p["valid_from"],"basis_points":p["rate_bps"]}
                for at,p in zip((before,after),policies,strict=True)]},
            {"source":"night receiving office","topic":"previous-admissions","observed":admissions},
            {"source":"carrier night shift","topic":"previous-return","observed":{
                "resubmitted":slips[0]["x_req_dedup_id"],"at":retry_at,"initial":admissions[0]["carrier"],
                "accepted_as":again,"available":leases}},
            {"source":"night treasury recorder","topic":"original-handoffs","observed":directions},
        ]
