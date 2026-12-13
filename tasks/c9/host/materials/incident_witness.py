"""Correlate the load desk's actual requests with observations inside both application owners."""
from collections import Counter
from .writer_graph import read


def trace_burst(cluster,jobs,replies):
    if len(jobs)!=len(replies) or not jobs:raise ValueError("incomplete pilot request record")
    transmitted=[]
    requested={}
    clock=[]
    for (role,route,data),reply in zip(jobs,replies,strict=True):
        span=reply["client_span"]
        if span in requested:raise ValueError("duplicate pilot span at origin")
        requested[span]=(role,"/v1/"+route)
        transmitted.append({"span":span,"office":role,"ticket":data["ticket"],"route":route,
                            "sent_ns":reply["sent_ns"],"done_ns":reply["done_ns"],"result":reply["status"]})
        clock.extend([(reply["sent_ns"],reply["wall_sent_ns"]),(reply["done_ns"],reply["wall_done_ns"])])
    roots=set(requested)
    observed=[]
    for role in ("orders","ledger"):
        for event in read(cluster,role):
            if event["event"]!="request-open" or event["span"] not in roots:continue
            if (event["service"],event["operation"])!=requested[event["span"]]:
                raise ValueError("incident request arrived at another owner")
            observed.append({"span":event["span"],"office":event["service"],"route":event["operation"],
                             "accepted_ns":event["at_ns"]})
    if Counter(r["span"] for r in observed)!=Counter(roots):
        raise ValueError("incident arrivals differ from the sending office's actual transmissions")
    times=sorted(clock)
    differences=[wall-steady for steady,wall in times]
    # A genuine step remains visible in the evidence; an unsuitable incident
    # reproduction must not ship an answer key that dismisses such an event.
    spread=max(differences)-min(differences)
    if spread>=1_000_000_000:
        raise ValueError("a wall clock discontinuity occurred in this pilot reproduction")
    return [
        {"source":"origin","topic":"one-admission-each","observed":transmitted},
        {"source":"production-router","topic":"dispatch-once","observed":sorted(observed,key=lambda r:r["accepted_ns"])},
        {"source":"timing-desk","topic":"traffic-clock","observed":{
            "observation_points":len(times),"monotonic_ns":[times[0][0],times[-1][0]],
            "wall_at_ends_ns":[times[0][1],times[-1][1]],"wall_minus_monotonic_spread_ns":spread}},
    ]
