"""Price signed customer riders and retrieve the original filed history."""
from treasury.rider_schedule import active


def apply_rider(request,base):
    owner=request.get("rider_owner")
    if not owner:return base
    term=active().choice(owner,request["market"],request["unit_code"],request["committed_at"])
    if term is None:return base
    detail=term.fee(base["gross_atoms"],request.get("contract_volume",0),request.get("commission_bps"))
    return {**base,"fee_atoms":detail["fee"],"net_atoms":base["gross_atoms"]-detail["fee"],
            "rider":term.line,"rider_until":term.window.until,"rate_origin":base["rate_origin"]+"/"+term.line}


def rate_history(store,request):
    return {"intervals":active().timeline(request["merchant"],request["market"],request["currency"],request["from"],request["until"])}
