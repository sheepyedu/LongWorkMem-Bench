"""Redeem a merchant's previously accepted nomination using the fields of the admitted order."""
from platform_runtime.peer import post


def consideration(event):
    binding = event["firm_nomination"]
    if not isinstance(binding, dict) or set(binding) != {"ticket","receipt"}:
        raise ValueError("firm nomination requires its ticket and receipt")
    if "commission_bps" in event or "rider_owner" in event:
        raise ValueError("a nominated booking cannot elect a new commission")
    request = {
        **binding, "merchant": event["segment_code"], "booking": event["booking_uuid"],
        "sequence": event["source_position"], "market": event["jurisdiction"], "currency": event["unit_code"],
        "committed_at": event["committed_at"], "units": event["base_units"], "action": event["transition"]
    }
    return post("PRICE","/v1/forward-consideration",request)
