"""Select the merchant desk for a converted consideration."""
from hashlib import sha256
import json
from platform_runtime.peer import post
from regions.registry import correspondent_terms


def accelerated(account, region, at):
    return correspondent_terms().terms(account,region,at)["permitted"]


def basis(event, now):
    if "firm_nomination" in event:
        from agreements.forward import consideration
        return consideration(event)
    request={"base_units":event["base_units"],"unit_code":event["unit_code"],
             "rate_band":event.get("merchant_tier","retail"),"commission_bps":event.get("commission_bps"),
             "committed_at":event["committed_at"],"posted_epoch":now}
    if "rider_owner" in event:
        if event["rider_owner"]!=event["segment_code"]:raise ValueError("rider belongs to another merchant")
        request.update(rider_owner=event["rider_owner"],market=event["jurisdiction"],contract_volume=event.get("contract_volume",0))
    if not accelerated(event["segment_code"], event["jurisdiction"],event["committed_at"]):
        return post("PRICE","/v1/quote",request)
    features={k:request[k] for k in ("base_units","unit_code","rate_band","commission_bps")}
    if "rider_owner" in request:features.update(owner=request["rider_owner"],market=request["market"],volume=request["contract_volume"])
    key=sha256(json.dumps(features,sort_keys=True).encode()).hexdigest()
    route={"tenant":event["segment_code"],"key":key}
    hit=post("REGIONAL_CACHE","/v1/read",route)
    if hit["hit"] and now<hit["value"]["expires"]:
        return hit["value"]["quote"]
    result=post("PRICE","/v1/quote",request)
    post("REGIONAL_CACHE","/v1/write",{**route,"value":{"quote":result,"expires":now+60}})
    return result
