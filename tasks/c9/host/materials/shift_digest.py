"""Turn an outgoing shift's cold samples into the summaries read by the receiving desk."""
from collections import Counter,defaultdict
from math import ceil


def envelope(record):
    data=record["record"]
    if "units" in data:
        return ("intake",data["origin"],data["asset"],data["operation"],data["band"])
    if "principal" in data:
        return ("journal",data["cohort"],data["kind"],data["pricing_source"])
    if "route" in data:
        return ("regional",data["route"])
    if "statement" in data or "control_account" in data:
        return ("cutoff",)
    return (record["channel"],data.get("origin",""))


def distribution(samples):
    ordered=sorted(samples)
    return {"n":len(ordered),"min":ordered[0],"p50":ordered[(len(ordered)-1)//2],
            "p95":ordered[ceil(.95*len(ordered))-1],"max":ordered[-1],"sum":sum(ordered)}


def summarize(rows):
    strata=defaultdict(list)
    for r in rows:
        strata[envelope(r)].append(r)
    result=[]
    for key,group in sorted(strata.items()):
        measures=defaultdict(list)
        messages=Counter()
        for r in group:
            data=r["record"]
            for field in ("units","principal","bytes","connection_observations","independent_publisher_observations"):
                if field in data:measures[field].append(data[field])
            if "posted" in data and "effective" in data:
                measures["publication_lag_seconds"].append(data["posted"]-data["effective"])
            if "statement" in data and "control_account" in data:
                statement=data["statement"];control=data["control_account"]
                if "merchant" in control:measures["view_minus_book_atoms"].append(statement["net"]+control["merchant"])
                measures["reported_movements"].append(statement["movements"])
            for field in ("client_observation","sampled_result"):
                if field in data:messages[str(data[field])]+=1
        result.append({"desk_slice":list(key),"seen":len(group),"first":group[0]["observed_epoch"],
                       "last":group[-1]["observed_epoch"],"measures":{k:distribution(v) for k,v in measures.items()},
                       "message_counts":dict(messages)})
        if len(group)<=2 or key[0] in {"cutoff","partner_reject"}:
            result.extend(group)
        else:
            result.extend((group[0],group[-1]))
    return result
